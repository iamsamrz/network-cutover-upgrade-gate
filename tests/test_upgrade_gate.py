import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from upgrade_gate import evaluate, invoke, main, snapshot, write_review

ROOT = Path(__file__).resolve().parents[1]
COMPARATOR = Path(os.environ.get(
    "CUTOVER_COMPARATOR", ROOT.parent / "network-cutover-regression-comparator/comparator.py"
))
PROMOTER = Path(os.environ.get(
    "CUTOVER_PROMOTER", ROOT.parent / "network-cutover-baseline-promoter/promoter.py"
))


class UpgradeGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.baseline = self.root / "baseline"
        self.candidate = self.root / "candidate"
        self.baseline.mkdir()
        self.candidate.mkdir()
        self.reports = {
            "summary.json": {"title": "Two-site lab"},
            "recovery.json": {"rollback_slack_seconds": 0},
            "handoff.json": {"open_items": [{"check": "Site B routing neighbor"}]},
        }
        for directory in (self.baseline, self.candidate):
            for name, payload in self.reports.items():
                self.write(directory / name, payload)
        self.write(self.candidate / "summary.json", {"title": "Reviewed label"})
        draft = subprocess.check_output([
            sys.executable, str(PROMOTER), "draft", "--baseline", str(self.baseline),
            "--candidate", str(self.candidate), "--comparator", str(COMPARATOR),
        ])
        approval = json.loads(draft)
        approval["reviewer"] = "Fictional reviewer"
        self.approval = self.root / "approval.json"
        self.write(self.approval, approval)

    def write(self, path, value):
        path.write_text(json.dumps(value, indent=2), encoding="utf-8")

    def args(self, output, approval=True):
        args = ["--baseline", str(self.baseline), "--candidate", str(self.candidate),
                "--comparator", str(COMPARATOR), "--promoter", str(PROMOTER), "--output", str(output)]
        if approval:
            args += ["--approval", str(self.approval)]
        return args

    def run_gate(self, name, code, approval=True):
        output = self.root / name
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(self.args(output, approval)), code)
        return output, json.loads((output / "verdict.json").read_text())

    def test_formatting_and_approved_label_pass(self):
        output, verdict = self.run_gate("approved", 0)
        self.assertEqual(verdict["promotion"]["status"], "promoted")
        self.assertIn("[Promotion receipt]", (output / "review.md").read_text())
        self.assertEqual((output / "promotion/baseline/summary.json").read_bytes(),
                         (self.candidate / "summary.json").read_bytes())
        for file, payload in self.reports.items():
            (self.candidate / file).write_text(json.dumps(payload, separators=(",", ":")))
        output, verdict = self.run_gate("formatting", 0)
        self.assertEqual(verdict["comparison"]["differences"], [])
        self.assertIsNone(verdict["promotion"])
        self.assertFalse((output / "promotion").exists())

    def test_lost_slack_and_missing_handoff_block(self):
        for filename, value, marker in [
            ("recovery.json", {"rollback_slack_seconds": -60}, "-60"),
            ("handoff.json", {"open_items": []}, "Site B routing neighbor"),
        ]:
            with self.subTest(filename=filename):
                self.write(self.candidate / filename, value)
                output, verdict = self.run_gate(filename + "-review", 1)
                self.assertEqual(verdict["status"], "blocked")
                self.assertEqual(len(verdict["promotion"]["unexpected_differences"]), 1)
                self.assertIn(marker, (output / "review.md").read_text())
                self.assertFalse((output / "promotion").exists())
                self.write(self.candidate / filename, self.reports[filename])

    def test_changes_without_approval_block(self):
        _, verdict = self.run_gate("no-approval", 1, approval=False)
        self.assertIn("need an approval", verdict["reason"])

    def test_invalid_directories_and_reports(self):
        with self.assertRaisesRegex(ValueError, "missing report directory"):
            snapshot(self.root / "missing", self.root / "copy")
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "no JSON reports"):
            snapshot(empty, self.root / "copy")
        (empty / "link.json").symlink_to(self.baseline / "summary.json")
        with self.assertRaisesRegex(ValueError, "regular JSON report"):
            snapshot(empty, self.root / "copy")
        for output, reason in [(self.candidate / "nested", "outside"), (empty, "outside")]:
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(self.args(output)), 2)
            self.assertIn(reason, error.getvalue())
        (self.candidate / "summary.json").write_text("{")
        with contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(self.args(self.root / "failed")), 2)
        self.assertIn("comparator.py exited 2", error.getvalue())
        self.assertFalse((self.root / "failed").exists())

    def test_inconsistent_tool_results_are_rejected(self):
        with patch("upgrade_gate.invoke", return_value=(0, {"status": "fail", "differences": [{}]})):
            with self.assertRaisesRegex(ValueError, "Comparator returned"):
                evaluate(self.baseline, self.candidate, COMPARATOR, PROMOTER, self.approval, self.root)
        with tempfile.TemporaryDirectory() as temp, patch("upgrade_gate.invoke", side_effect=[
            (1, {"status": "fail", "differences": [{}]}), (0, {"status": "blocked"}),
        ]):
            with self.assertRaisesRegex(ValueError, "Baseline Promoter returned"):
                evaluate(self.baseline, self.candidate, COMPARATOR, PROMOTER, self.approval, Path(temp))
        with patch("upgrade_gate.subprocess.run", return_value=subprocess.CompletedProcess([], 2, "", "invalid")):
            with self.assertRaisesRegex(ValueError, "exited 2"):
                invoke(COMPARATOR, [])

    def test_incomplete_review_export_is_removed(self):
        output = self.root / "partial"
        with patch("upgrade_gate.markdown", side_effect=ValueError("malformed review")):
            with self.assertRaisesRegex(ValueError, "malformed review"):
                write_review(output, {}, self.root / "promotion")
        self.assertFalse(output.exists())
