"""Frozen synthetic acceptance cases; not a model benchmark."""
import importlib.util
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator, FormatChecker
from evaluations.evaluate import ROOT, REPO, client_for, run
from patchproof.guard import check

PROJECT = ROOT.parent
spec = importlib.util.spec_from_file_location("evidence_export", PROJECT / "examples/export_evidence.py")
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)
validator = Draft202012Validator(
    json.loads((PROJECT / "examples/evidence-envelope.schema.json").read_text()),
    format_checker=FormatChecker(),
)

class FixedEvaluationTests(unittest.TestCase):
    def test_all_frozen_cases(self):
        results = run()
        metrics = results["metrics"]
        self.assertEqual(len(results["cases"]), 10)
        self.assertEqual(metrics["complete_pass"], 10, results)
        self.assertEqual(metrics["critical_unknown_promotion"], 0, results)
        self.assertEqual(metrics["false_existing_work"], 0, results)
        self.assertEqual(metrics["false_candidate"], 0, results)

    def test_all_frozen_cases_export_schema_valid_and_keep_claim_state(self):
        cases = json.loads((ROOT / "cases.json").read_text())
        gold = json.loads((ROOT / "gold.json").read_text())
        for case in cases:
            with self.subTest(case=case["id"]):
                report = check(client_for(case["kind"]), REPO, 129).as_dict()
                envelope = exporter.export(report, "frozen-" + case["id"])
                validator.validate(envelope)
                expected = gold[case["id"]]["status"]
                self.assertEqual(envelope["decision"]["code"], expected)
                self.assertEqual(envelope["decision"]["claim_state"],
                                 "unknown" if expected == "unknown" else "observed_metadata")
