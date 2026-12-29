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

For machine-readable output, add `--json`. To install the `patchproof` command, run `python -m pip install .` in your Python environment.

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
  Open or merged PR references this issue
  PR #131 (open): https://github.com/Echolonius/testwash/pull/131
```

Example captured on 29 December 2026; the live status may change.

## What it does

- Scans open issues and detects assigned or closed issues.
- Combines the issue timeline, live open pull requests and GitHub PR search.
- Reports linked open or merged pull requests, with evidence links.
- Marks incomplete checks as unknown instead of calling them safe.
- Can be run again immediately before opening a PR.

`check` returns 0 for a candidate, 1 for an existing/assigned/closed issue and 2 for unknown/error.

## Development

```bash
python -m unittest discover -s tests -v
```

## Limitations

This is an early release. GitHub search can lag, references may be absent, and a live PR scan is capped at 100. A candidate means no matching explicit reference was found in the checked sources, not proof nobody is working on it. Check contributor rules and unlinked work manually. No repository is modified; no code is executed or submitted by PatchProof.

## Roadmap

- Evidence-based task planning
- Isolated patch generation and regression verification
- Human-reviewed pull request preparation

MIT licensed.
