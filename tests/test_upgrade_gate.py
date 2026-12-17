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
