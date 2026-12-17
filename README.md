# Network Cutover Upgrade Gate

[![Tests](https://github.com/iamsamrz/network-cutover-upgrade-gate/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-cutover-upgrade-gate/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-cutover-upgrade-gate)](https://github.com/iamsamrz/network-cutover-upgrade-gate/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#quick-start)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiamsamrz%2Fnetwork-cutover-upgrade-gate%2Fcoverage-badge%2Fcoverage-badge.json)](https://github.com/iamsamrz/network-cutover-upgrade-gate/actions/workflows/tests.yml)

Gate a cutover tool upgrade by comparing a known-good Lab report bundle with a candidate bundle. Unchanged report values pass. Changed values require an exact, reviewed approval before the gate exports a proposed baseline and receipt.

## Quick start

Use Python 3.9 or later. Run [Network Cutover Lab](https://github.com/iamsamrz/network-cutover-lab) with the baseline and candidate pins in separate checkouts and save each run’s reports to its own directory. From this repository, use trusted v1.0.0 checkouts of [Regression Comparator](https://github.com/iamsamrz/network-cutover-regression-comparator) and [Baseline Promoter](https://github.com/iamsamrz/network-cutover-baseline-promoter).

```sh
python3 upgrade_gate.py --baseline baseline-reports --candidate candidate-reports \
  --comparator ../network-cutover-regression-comparator/comparator.py \
  --promoter ../network-cutover-baseline-promoter/promoter.py \
  --approval reviewed-approval.json --output upgrade-review
```

Omit `--approval` to allow only unchanged report values. The CLI writes `review.md` and `verdict.json` on either verdict, and adds `promotion/` only when an approved change promotes. Exit 0 means PASS, exit 1 means BLOCKED, and exit 2 means invalid inputs or a tool error. Use a new output directory outside both report bundles.

## Two-site PR demo

The workflow regenerates a baseline from the pinned Lab release. [Candidate case](examples/candidate-case.json) selects a fictional variant. The approval is read from the base commit on pull requests.

| Demo case | Result |
| --- | --- |
| `formatting` | PASS. Spacing and key order changes leave report values intact. |
| `approved-label` | PASS. The exact label change is approved, so the artifact includes a proposed baseline and receipt. |
| `lost-slack` | BLOCKED. Parallel validation slips to a 60-second shortfall beyond the approved label change. |
| `missing-site-b` | BLOCKED. Site B’s unresolved routing-neighbor item is removed beyond the approved label change. |

The [Tests workflow](https://github.com/iamsamrz/network-cutover-upgrade-gate/actions/workflows/tests.yml) uploads Markdown and JSON under **upgrade-reviews**, including for blocked candidates. Make the `upgrade-gate` job required for protected branches. For real pin-upgrade PRs, supply reports from both Lab runs and keep the gate scripts, upstream tool pins, and approval source in the trusted workflow. The demo selects prepared report mutations to exercise the policy.

See the [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md).
