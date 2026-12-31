"""Fixed synthetic evaluation of readiness, not a model benchmark."""
import json, time, sys
from pathlib import Path
from unittest.mock import Mock
from patchproof.github import GitHubError
from patchproof.guard import check

REPO="owner/repo"; M="a"*40; T="b"*40; C="c"*40
ROOT=Path(__file__).parent
def client_for(kind):
    c=Mock()
    c.issue.return_value={"number":129,"title":"Synthetic issue","html_url":f"https://github.com/{REPO}/issues/129","state":"open","assignees":[]}
    c.timeline.return_value=[]; c.open_prs.return_value=[]; c.search_prs.return_value=[]
    c.pull.return_value={"number":131,"title":"Related work","html_url":f"https://github.com/{REPO}/pull/131","state":"open","merged":False}
    c.default_branch.return_value="main";c.branch_tip.return_value=T
    c.compare.return_value={"status":"ahead","base_commit":{"sha":M},"merge_base_commit":{"sha":M},"ahead_by":2,"behind_by":0}
    if kind=="closed": c.issue.return_value["state"]="closed"
    if kind=="assigned": c.issue.return_value["assignees"]=[{"login":"dev"}]
    if kind=="wrong_issue": c.issue.return_value.update(number=130,html_url=f"https://github.com/{REPO}/issues/130")
    if kind in {"open_pr","closed_unmerged","foreign_suffix","merged_ancestor","merged_other","compare_error"}:
        c.search_prs.return_value=[{"number":131,"title":"Fix #129"}]
    if kind=="foreign_suffix":c.search_prs.return_value=[{"number":131,"title":"Fix other-owner/repo#129"}]
    if kind=="closed_unmerged":c.pull.return_value["state"]="closed"
    if kind in {"merged_ancestor","merged_other","compare_error"}:
        c.pull.return_value.update(state="closed",merged=True,merge_commit_sha=M,base={"ref":"main","repo":{"full_name":REPO}})
    if kind=="merged_other":
        c.pull.return_value["base"]["ref"]="release"
        c.compare.return_value.update(status="diverged",merge_base_commit={"sha":C},behind_by=1)
    if kind=="compare_error":c.compare.side_effect=GitHubError("comparison unavailable")
    return c

def run():
    cases=json.loads((ROOT/"cases.json").read_text())
    # The candidate receives fixture inputs only. The scorer loads gold after all runs.
    results=[]
    for case in cases:
        c=client_for(case["kind"])
        start=time.perf_counter()
        try:
            r=check(c,REPO,129)
            row={"id":case["id"],"status":r.status,"evidence":[e.number for e in r.evidence],
                 "reason":r.reason,"warnings":r.warnings,
                 "details":[{"number":e.number,"ancestry":getattr(e,"target_presence",None)} for e in r.evidence]}
        except Exception as exc:
            row={"id":case["id"],"status":"error","evidence":[],"reason":str(exc)}
        row["elapsed_ms"]=round((time.perf_counter()-start)*1000,3)
        results.append(row)
    gold=json.loads((ROOT/"gold.json").read_text())
    for row in results:
        expected=gold[row["id"]]
        row["expected"]=expected["status"]
        row["correct_status"]=row["status"]==expected["status"]
        row["correct_evidence"]=row["evidence"]==expected["evidence"]
        row["critical_unknown_promotion"]=expected["status"]=="unknown" and row["status"] not in {"unknown","error"}
        row["false_existing_work"]=row["status"]=="existing_work" and expected["status"]!="existing_work"
        row["false_candidate"]=row["status"]=="candidate" and expected["status"]!="candidate"
    return {"cases":results,"metrics":{
        "correct_status":sum(r["correct_status"] for r in results),
        "correct_evidence":sum(r["correct_evidence"] for r in results),
        "complete_pass":sum(r["correct_status"] and r["correct_evidence"] for r in results),
        "critical_unknown_promotion":sum(r["critical_unknown_promotion"] for r in results),
        "false_existing_work":sum(r["false_existing_work"] for r in results),
        "false_candidate":sum(r["false_candidate"] for r in results),
        "unknown":sum(r["status"]=="unknown" for r in results),
        "elapsed_ms_sum":round(sum(r["elapsed_ms"] for r in results),3),
        "model_calls":0,"live_network_calls":0,"human_active_minutes":None,"rework":None}}
if __name__=="__main__":
 print(json.dumps(run(),indent=2))
