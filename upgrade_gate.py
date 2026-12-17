"""Gate cutover tool upgrades on report equality or an exact approved promotion."""

import argparse
from html import escape
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def snapshot(source, target):
    if not source.is_dir():
        raise ValueError(f"missing report directory: {source}")
    for file in sorted(source.rglob("*.json")):
        if file.is_symlink() or not file.is_file():
            raise ValueError(f"expected a regular JSON report: {file}")
        destination = target / file.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, destination)
    if not target.exists():
        raise ValueError(f"no JSON reports in {source}")


def invoke(script, args, allowed=(0, 1)):
    result = subprocess.run(
        [sys.executable, "-I", str(script.resolve()), *map(str, args)],
        capture_output=True, text=True, timeout=90,
    )
    if result.returncode not in allowed:
        raise ValueError(f"{script.name} exited {result.returncode}: {result.stderr.strip()}")
    return result.returncode, json.loads(result.stdout)


def evaluate(baseline, candidate, comparator, promoter, approval, directory):
    before, after = directory / "before", directory / "after"
    snapshot(baseline, before)
    snapshot(candidate, after)
    common = ["--baseline", before, "--candidate", after]
    code, comparison = invoke(comparator, [*common, "--format", "json"])
    differences = comparison["differences"]
    if (not isinstance(differences, list)
            or comparison["status"] != ("fail" if differences else "pass")
            or code != int(bool(differences))):
        raise ValueError("Comparator returned an inconsistent result")

    promotion = None
    if not differences:
        status, reason = "pass", "No report values changed."
    elif approval is None:
        status, reason = "blocked", "Report differences need an approval from the review workflow."
    else:
        code, promotion = invoke(promoter, [
            "promote", *common, "--comparator", comparator.resolve(), "--approval",
            approval.resolve(), "--output", directory / "promotion",
        ])
        expected = "blocked" if code else "promoted"
        if promotion["status"] != expected:
            raise ValueError("Baseline Promoter returned an inconsistent result")
        if code:
            status, reason = "blocked", "The approval did not cover the exact candidate differences."
        else:
            status, reason = "pass", "Every report difference matches the reviewed approval."
    return {"status": status, "reason": reason, "comparison": comparison, "promotion": promotion}


def markdown_text(text):
    return "".join("\\" + char if char in "\\`*_{}[]~|" else char
                   for char in escape(" ".join(text.split()), quote=False))


def markdown(report):
    lines = ["# Cutover upgrade review", "", f"**{report['status'].upper()}**", "", report["reason"]]
    differences = report["comparison"]["differences"]
    if differences:
        lines.extend(["", "## Report differences", ""])
    for item in differences:
        file = markdown_text(item["file"])
        path = markdown_text(item.get("path") or "(root)")
        lines.append(f"- **{file}** · {item['kind'].replace('_', ' ')} at {path}")
        for key in ("before", "after"):
            if key in item:
                value = markdown_text(json.dumps(item[key], sort_keys=True))
                lines.append(f"  - {key.capitalize()}: {value}")
    promotion = report["promotion"]
    if promotion is not None:
        if promotion["status"] == "promoted":
            lines.extend(["", "[Proposed baseline](promotion/baseline/) · [Promotion receipt](promotion/receipt.md)"])
        else:
            lines.extend(["", f"- Unexpected differences: {len(promotion['unexpected_differences'])}",
                          f"- Unused approvals: {len(promotion['unused_approvals'])}",
                          f"- Stale baseline: {'yes' if promotion['stale_baseline'] else 'no'}"])
    return "\n".join(lines) + "\n"


def write_review(output, report, staged_promotion):
    output.mkdir()
    try:
        (output / "review.md").write_text(markdown(report), encoding="utf-8")
        (output / "verdict.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if staged_promotion.is_dir():
            shutil.copytree(staged_promotion, output / "promotion")
    except (OSError, TypeError, ValueError, KeyError):
        shutil.rmtree(output)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "comparator", "promoter", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--approval", type=Path, help="reviewed JSON approval from the trusted workflow")
    args = parser.parse_args(argv)
    try:
        output = args.output.resolve()
        if output.exists() or any(output.is_relative_to(path.resolve())
                                  for path in (args.baseline, args.candidate)):
            raise ValueError("output must be new and outside the input report directories")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = evaluate(args.baseline, args.candidate, args.comparator, args.promoter, args.approval, root)
            write_review(output, report, root / "promotion")
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"Invalid upgrade input: {exc}", file=sys.stderr)
        return 2
    print(f"{report['status'].upper()}: {output / 'review.md'}")
    return int(report["status"] == "blocked")


if __name__ == "__main__":
    sys.exit(main())
