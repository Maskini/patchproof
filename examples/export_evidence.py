"""Portable, opt-in adapter for PatchProof readiness JSON; no network or writes."""
import argparse
import json
import re
import sys
import uuid
from datetime import datetime

STATES={"candidate","assigned","closed","existing_work","unknown"}
def nonempty(x):
    return isinstance(x,str) and bool(x.strip())

def valid_sha(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{40}",value) is not None

def valid_branch(branch):
    # Match the scanner's branch-name restrictions while keeping this adapter standalone.
    return (isinstance(branch,str) and bool(branch) and branch!="@"
            and not branch.startswith(("-","/")) and not branch.endswith(("/","."))
            and ".." not in branch and "@{" not in branch
            and not any(ord(c)<=32 or ord(c)==127 or c in "~^:?*[\\" for c in branch)
            and all(part and not part.startswith(".") and not part.endswith(".lock")
                    for part in branch.split("/")))

def export(report,run_id):
    if not isinstance(report,dict) or not nonempty(run_id): raise ValueError("Invalid report or run ID")
    repo=report["repository"]; number=report["issue"]
    if not isinstance(repo,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+",repo) or type(number) is not int or number<1:
        raise ValueError("Invalid issue identity")
    status=report["status"]; timestamp=report["checked_at"]; reason=report["reason"]
    if status not in STATES or not nonempty(reason) or not isinstance(timestamp,str):
        raise ValueError("Invalid status, reason or timestamp")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})",timestamp) is None:
        raise ValueError("Invalid RFC 3339 timestamp")
    parsed=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    if parsed.tzinfo is None: raise ValueError("Timestamp must include timezone")
    if not isinstance(report["evidence"],list) or not isinstance(report["warnings"],list) or any(not nonempty(x) for x in report["warnings"]):
        raise ValueError("Invalid evidence/warnings")
    evidence=[];revisions=set();targets=set();numbers=set();known_work=False;merged_present=False
    for item in report["evidence"]:
        n=item["number"];url=item["url"];state=item["state"];source=item["source"]
        if type(n) is not int or n<1 or n in numbers or not isinstance(url,str) or url.lower()!=f"https://github.com/{repo}/pull/{n}".lower():
            raise ValueError("Unverified or duplicate PR identity")
        if state not in {"open","closed","merged"} or not nonempty(source):
            raise ValueError("Invalid PR evidence state")
        numbers.add(n)
        presence=item.get("target_presence");sha=item.get("target_sha");target=item.get("target_ref")
        merge_sha=item.get("merge_commit_sha");base=item.get("base_ref")
        if target is not None and not valid_branch(target):
            raise ValueError("Invalid target branch")
        if base is not None and not valid_branch(base):
            raise ValueError("Invalid PR base branch")
        if merge_sha is not None and not valid_sha(merge_sha):
            raise ValueError("Invalid PR merge revision")
        if sha is not None:
            if not valid_sha(sha) or target is None:
                raise ValueError("Invalid target revision")
            revisions.add(sha);targets.add(target)
        if presence is not None and presence not in {"ancestor","not_ancestor","unknown"}:
            raise ValueError("Invalid ancestry evidence")
        if presence in {"ancestor","not_ancestor"} and (state!="merged" or sha is None or merge_sha is None or base is None):
            raise ValueError("Ancestry without pinned merge and target provenance")
        merged_present |= state=="merged"
        known_work |= state=="open" or (state=="merged" and presence=="ancestor")
        evidence.append({"claim":f"Referenced PR #{n}", "locator":url,
                         "observed":f"{state}; source={source}; target ancestry={presence or 'not assessed'}; base={base or 'unknown'}; merge={merge_sha or 'unknown'}; target={target or 'unknown'}; target SHA={sha or 'unknown'}",
                         "verification":"observed"})
    if status=="existing_work" and not known_work:
        raise ValueError("Existing-work decision lacks an open PR or verified ancestor")
    if status=="candidate" and (known_work or merged_present or report["warnings"]):
        raise ValueError("Candidate decision contradicts its evidence or warnings")
    if len(revisions)>1 or len(targets)>1:
        raise ValueError("Multiple pinned target revisions in one issue check")
    # Readiness is an observation, never semantic proof of a functioning fix.
    return {"schema_version":"1.0","run_id":run_id,"checked_at":timestamp,
            "objective":"Check issue readiness without duplicating engineering work",
            "scope":f"{repo} issue #{number}"+(f" on {next(iter(targets))}" if targets else ""),
            "source_revision":next(iter(revisions),None),
            "decision":{"code":status,"reason":reason,"claim_state":"unknown" if status=="unknown" else "observed_metadata"},
            "evidence":[{"claim":"Issue readiness check","locator":f"https://github.com/{repo}/issues/{number}","observed":reason,"verification":"unknown" if status=="unknown" else "observed"}]+evidence,
            "limitations":["Read-only metadata/history triage; semantic correctness is not verified."]+report["warnings"],
            "next_action":"Review manually before working." if status=="unknown" else "Review the evidence and avoid duplicate work." if status in {"existing_work","assigned","closed"} else "Investigate the candidate; recheck current evidence before changing code."}
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--run-id",default=None)
    args=p.parse_args(argv)
    try:
        raw=json.load(sys.stdin)
        run_id = str(uuid.uuid4()) if args.run_id is None else args.run_id
        if not nonempty(run_id): raise ValueError("Invalid run ID")
        if isinstance(raw,list):
            records=[export(r,f"{run_id}-{i+1}") for i,r in enumerate(raw)]
        else: records=export(raw,run_id)
        print(json.dumps(records,indent=2));return 0
    except (ValueError,TypeError,KeyError) as exc:
        print(f"Invalid report: {exc}",file=sys.stderr);return 2
if __name__=="__main__": raise SystemExit(main())
