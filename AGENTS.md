# PatchProof Engineering Workflow

PatchProof is provider-independent and read-only with respect to GitHub. Keep source code, fixtures, and examples generic and public-safe. Never introduce employer or customer information, credentials, or private repository details.

## Intake and definition of done

1. Read the actual assignment, current branch, affected tests and existing issue/PR evidence. Distinguish a hypothesis, reproduced defect, tested candidate, integrated change, and verified outcome.
2. Write the smallest focused failing regression for a demonstrated defect. Make the smallest effective implementation change; keep unrelated work out.
3. Treat absent, incomplete, malformed or contradictory source coverage as unknown. Do not equate merged or closed metadata with a functional fix. An independently verified positive finding can survive incomplete unrelated evidence.
4. Run the existing suite plus affected entry-point tests and the frozen evaluation. Inspect the diff and retain the evidence needed for a clean replay. Preserve uncertainty and explicit limitations.
5. Update README or schema references only where behavior changes. Keep the optional evidence export provider-neutral and offline; it must not elevate metadata to semantic correctness.
6. Publication remains a separate human-reviewed action. Do not push merely because local verification passed.

## Reproduction

```bash
python -m pip install -r requirements-evidence-test.txt
python -m unittest discover -s tests -v
python -m evaluations.evaluate
```

The fixed evaluation is a synthetic regression suite, not a population-wide benchmark. Keep its gold cases stable; add new cases for genuinely new failure modes. Keep CI dependency changes explicit and do not require a paid model or agent runtime for deterministic checks.
