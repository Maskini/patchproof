import copy,importlib.util,json,unittest,subprocess,sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("export_evidence",ROOT/"examples/export_evidence.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
V=Draft202012Validator(json.loads((ROOT/"examples/evidence-envelope.schema.json").read_text()),format_checker=FormatChecker())
class ExportTests(unittest.TestCase):
 def setUp(self):
    self.report={"repository":"owner/repo","issue":129,"title":"Synthetic","status":"unknown","reason":"Merged elsewhere; target unknown","checked_at":"2026-12-31T12:00:00Z","warnings":["Compare unavailable"],"evidence":[{"number":131,"title":"Fix","state":"merged","url":"https://github.com/owner/repo/pull/131","source":"GitHub PR search","target_ref":"main","target_sha":"b"*40,"target_presence":"unknown","base_ref":"main","merge_commit_sha":"a"*40}]}
 def test_contract(self):
    out=module.export(self.report,"eval-1")
    self.assertFalse(list(V.iter_errors(out)));self.assertEqual(out["decision"]["claim_state"],"unknown")
    self.assertEqual(out["source_revision"],"b"*40);self.assertEqual(len(out["evidence"]),2)
 def test_merged_not_verified_outcome(self):
    self.report["status"]="existing_work";self.report["evidence"][0]["target_presence"]="ancestor"
    out=module.export(self.report,"eval-2")
    self.assertEqual(out["decision"]["claim_state"],"observed_metadata")
 def test_ancestry_needs_valid_merge_provenance(self):
    self.report["status"]="existing_work";self.report["evidence"][0].update(target_presence="ancestor",base_ref="main",merge_commit_sha="a"*40)
    for key,value in [("merge_commit_sha",None),("merge_commit_sha","invalid"),("base_ref",None),("base_ref","release~1"),("target_ref","main~1")]:
        with self.subTest(key=key,value=value):
            report=copy.deepcopy(self.report);report["evidence"][0][key]=value
            with self.assertRaises(ValueError):module.export(report,"eval-provenance")
 def test_export_retains_pinned_merge_provenance(self):
    self.report["status"]="existing_work";self.report["evidence"][0].update(target_presence="ancestor",base_ref="release",merge_commit_sha="a"*40)
    out=module.export(self.report,"eval-provenance")
    self.assertFalse(list(V.iter_errors(out)))
    self.assertIn("a"*40,out["evidence"][1]["observed"])
    self.assertIn("release",out["evidence"][1]["observed"])
 def test_wrong_pr_identity(self):
    self.report["evidence"][0]["url"]="https://github.com/foreign/repo/pull/131"
    with self.assertRaises(ValueError):module.export(self.report,"eval-3")
 def test_duplicate_pr_identity(self):
    self.report["evidence"].append(copy.deepcopy(self.report["evidence"][0]))
    with self.assertRaises(ValueError):module.export(self.report,"eval-4")
 def test_bad_revision(self):
    self.report["evidence"][0]["target_sha"]="main"
    with self.assertRaises(ValueError):module.export(self.report,"eval-5")
 def test_ancestry_needs_sha(self):
    self.report["evidence"][0].update(target_sha=None,target_presence="ancestor")
    with self.assertRaises(ValueError):module.export(self.report,"eval-6")
 def test_no_evidence_candidate(self):
    self.report.update(status="candidate",evidence=[],warnings=[],reason="No matching explicit PR found")
    out=module.export(self.report,"eval-7");self.assertIsNone(out["source_revision"]);self.assertFalse(list(V.iter_errors(out)))

 def test_unverified_merge_does_not_support_existing_work(self):
    self.report["status"]="existing_work"
    with self.assertRaises(ValueError):module.export(self.report,"eval-8")
 def test_candidate_with_uncertain_merge_rejected(self):
    self.report["status"]="candidate"
    with self.assertRaises(ValueError):module.export(self.report,"eval-9")

 def run_cli(self, value, *args):
    return subprocess.run([sys.executable,str(ROOT/"examples/export_evidence.py"),*args],
                          input=json.dumps(value),capture_output=True,text=True)
 def test_automatic_scan_run_id_is_shared(self):
    result=self.run_cli([self.report,self.report])
    self.assertEqual(result.returncode,0,result.stderr)
    a,b=json.loads(result.stdout)
    self.assertEqual(a["run_id"].rsplit("-",1)[0],b["run_id"].rsplit("-",1)[0])
    self.assertTrue(a["run_id"].endswith("-1"))
    self.assertTrue(b["run_id"].endswith("-2"))
    self.assertFalse(list(V.iter_errors(a)))
 def test_explicit_run_id(self):
    result=self.run_cli([self.report,self.report],"--run-id","my-run")
    self.assertEqual(result.returncode,0,result.stderr)
    self.assertEqual([x["run_id"] for x in json.loads(result.stdout)],["my-run-1","my-run-2"])
 def test_malformed_timestamp_rejected(self):
    for timestamp in ["2026-12-31 12:00:00+00:00","2026-12-31T12:00Z","2026-02-31T12:00:00Z"]:
        with self.subTest(timestamp=timestamp):
            self.report["checked_at"]=timestamp
            with self.assertRaises(ValueError):module.export(self.report,"eval-10")
 def test_scan_bad_record_does_not_emit_partial_json(self):
    result=self.run_cli([self.report,{"status":"candidate"}],"--run-id","my-run")
    self.assertEqual(result.returncode,2)
    self.assertEqual(result.stdout,"")
 def test_empty_scan_and_invalid_run_id(self):
    self.assertEqual(json.loads(self.run_cli([]).stdout),[])
    self.assertEqual(self.run_cli([],"--run-id"," ").returncode,2)
