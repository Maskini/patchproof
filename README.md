<div align="center">
  <img src="assets/wolf.png" alt="PatchProof wolf mascot" width="180">

  <h1>PatchProof</h1>

  <strong>Know before you fix.</strong>

  Find existing work on GitHub issues before writing code.

  <a href="https://github.com/Maskini/patchproof/actions/workflows/tests.yml"><img src="https://github.com/Maskini/patchproof/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE">MIT license</a>

  <a href="#quick-start">Quick start</a> · <a href="#what-it-does">How it works</a> · <a href="#roadmap">Roadmap</a>
</div>

---

## Quick start

Requirements: Python 3.10+ and [GitHub CLI](https://cli.github.com/) authenticated with access to the repository.

```bash
git clone https://github.com/Maskini/patchproof.git
cd patchproof
python -m patchproof scan owner/repo --limit 5
python -m patchproof check owner/repo 129 --json
```

Optional: `pip install .` adds the `patchproof` command.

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
