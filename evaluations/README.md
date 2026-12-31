# Fixed readiness evaluation

Run from the repository root with `python -m evaluations.evaluate`.
The ten fixed synthetic fixtures in cases.json have independent acceptance expectations in gold.json.
The scorer collects observations before loading the key. It checks status, evidence numbers, and false-confidence promotions.
Public baseline b66b4916e7639aa337d8979890b7aef7b0859701 previously achieved six of ten complete matches; the cumulative candidate achieved ten of ten. Neither the baseline nor this small synthetic suite establishes overall production accuracy.
The regression suite also validates each resulting portable evidence envelope. Keep the key stable to make longitudinal comparisons meaningful; extend the suite with new cases for genuinely new failure modes.
