"""Prepare a fictional upgrade scenario from a genuine Cutover Lab run."""

import argparse
import json
from pathlib import Path
import shutil


def edit(path, update):
    report = json.loads(path.read_text(encoding="utf-8"))
    update(report)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def make_candidate(baseline, output, case):
    if output.resolve().is_relative_to(baseline.resolve()):
        raise ValueError("candidate directory must be outside the baseline")
    shutil.copytree(baseline, output)
    if case == "formatting":
        for path in output.rglob("*.json"):
            report = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps(report, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        return

    edit(output / "summary.json", lambda report: report.update(report_title="Two-site upgrade review"))
    if case == "lost-slack":
        def lose_slack(report):
            parallel = next(option for option in report["options"] if option["id"] == "parallel-validation")
            parallel.update(rollback_slack_seconds=-60, projected_finish="2026-12-20T04:46:00+00:00",
                            status="shortfall")
        edit(output / "parallel-validation/recovery-options.json", lose_slack)
    elif case == "missing-site-b":
        def remove_item(report):
            items = report["open_items"]
            report["open_items"] = [item for item in items if item["check"] != "Site B routing neighbor"]
            if len(items) == len(report["open_items"]):
                raise ValueError("expected a Site B routing neighbor handoff item")
        edit(output / "rollback-to-closeout/handoff.json", remove_item)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", choices=("formatting", "approved-label", "lost-slack", "missing-site-b"), required=True)
    args = parser.parse_args()
    make_candidate(args.baseline, args.output, args.case)
