<div align="center">
  <img src="assets/wolf.png" alt="PatchProof wolf mascot" width="180">

  <h1>PatchProof</h1>

  <strong>Know before you fix.</strong>

  Find existing work on GitHub issues before writing code.

  <a href="https://github.com/Maskini/patchproof/actions/workflows/tests.yml"><img src="https://github.com/Maskini/patchproof/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE">MIT license</a>

  <a href="#quick-start">Quick start</a> · <a href="#workflow">How it works</a> · <a href="#roadmap">Roadmap</a>
</div>

---

## Why PatchProof?

Before starting a GitHub issue, check whether someone is already working on it. PatchProof brings the issue state, linked pull requests and search results together in one read-only report.

## Quick start

Requirements: Python 3.10+ and [GitHub CLI](https://cli.github.com/) with repository access.

```bash
gh auth login
git clone https://github.com/Maskini/patchproof.git
cd patchproof
python -m patchproof scan owner/repo --limit 5
```

Check one issue before starting work:

```bash
python -m patchproof check owner/repo 129
```

For machine-readable output, add `--json`. Use `--target release/next` on either command to check merged PR history against a specific branch instead of the repository default. To install the `patchproof` command, run `python -m pip install .` in your Python environment.

## Workflow

```mermaid
flowchart TD
    A["GitHub repository / issue"] --> B["Read issue and related pull requests"]
    B --> C["Compare live PRs, timeline and search"]
    C --> D{"Readiness decision"}
    D -->|"Existing work"| E["Show matching PR"]
    D -->|"Assigned / closed"| F["Skip"]
    D -->|"Incomplete evidence"| G["Manual review"]
    D -->|"Candidate"| H["Investigate issue"]
    H --> I["Recheck before submitting"]
    I --> C
```

PatchProof currently produces this readiness report. Fixing, independent test execution and PR preparation are planned next steps.

## Example

A real check against an open-source issue found an existing pull request instead of recommending duplicate work:

```text
$ python -m patchproof check Echolonius/testwash 129
#129 [existing_work] Add unit tests for scripts/audit_oss_prs.py JSON summary and error handling
  Open PR references this issue
  PR #131 (open): https://github.com/Echolonius/testwash/pull/131
```

Example captured on 29 December 2026; the live status may change.

## What it does

- Scans open issues and detects assigned or closed issues. Verifies issue identity and required metadata; rejects malformed or duplicate issue inventories.
- Combines the issue timeline, live open pull requests and GitHub PR search. Handles consecutive paginated JSON responses without requiring the newer GitHub CLI --slurp flag, validates each page, and flags malformed or duplicate listing rows instead of treating them as proof of absence.
- Reports linked open or merged pull requests, with evidence links verified against the exact repository and PR number. Rejects inconsistent or malformed PR state data.
- For merged PR references, records the PR base, GitHub's merge commit SHA, the pinned target branch SHA and commit ancestry. A merged PR only counts as existing work on the target if its merge commit is in the pinned history; otherwise it is unknown unless another open or verified merged PR establishes existing work.
- Marks incomplete checks as unknown instead of calling them safe.
- Can be run again immediately before opening a PR.

`check` returns 0 for a candidate, 1 for an existing/assigned/closed issue and 2 for unknown/error.

`scan` returns 0 when all reported issues have a known status (including an empty scan), and 2 if any issue is unknown or a scan error occurs. Completed reports are still printed in text or JSON when an individual issue cannot be fetched or validated. A malformed inventory is a scan error rather than a successful empty scan.

## Portable evidence export

The optional adapter transforms a saved PatchProof JSON report into a provider-independent, versioned evidence envelope. It is local-only and uses the Python standard library. The adapter does not contact a model, GitHub or another service.

```bash
python examples/export_evidence.py --run-id sample < examples/synthetic-current-report.json
```

A scan JSON array is exported as an array; all records from one invocation share a run ID prefix. To export real results, save JSON from `check` or `scan` first and inspect the exit status (2 means unknown/error). Export does not turn a readiness observation into proof of a functioning fix; unresolved evidence remains unknown. See `examples/evidence-envelope.schema.json` for the shared contract. Invalid input returns exit 2 without partial stdout.

## Development

```bash
python -m pip install -r requirements-evidence-test.txt
python -m unittest discover -s tests -v
python -m evaluations.evaluate
```

The fixed offline evaluation under `evaluations/` checks ten synthetic scenarios against an explicit expected-status and evidence key. Its results are regression evidence for those cases, not a population-wide accuracy estimate. No API/model calls occur.

## Limitations

This is an early release. GitHub search can lag, references may be absent, and a live PR scan is capped at 100. A candidate means no matching explicit reference was found in the checked sources, not proof nobody is working on it. An ancestor merge commit proves only commit-history membership at the pinned revision, not that the fix still works (it could have been reverted). A non-ancestor does not rule out equivalent cherry-picked or independently implemented changes. Closed issue state also is not proof of a fix. Target revisions are pinned per issue check, not for the entire scan. Independent source-code and regression verification are still planned. Check contributor rules and unlinked work manually. No repository is modified; no code is executed or submitted by PatchProof.

## Roadmap

- Evidence-based task planning
- Isolated patch generation and regression verification
- Human-reviewed pull request preparation

MIT licensed.
