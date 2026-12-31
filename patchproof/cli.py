"""Command line entry point."""
import argparse
import json
import sys
from .github import GitHub, GitHubError, validate_repo, validate_branch
from .guard import check, scan


def positive_number(value):
    num = int(value)
    if num < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return num


def main(argv=None):
    parser = argparse.ArgumentParser(prog="patchproof", description="Check GitHub issues before working on them.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "check"):
        cmd = sub.add_parser(name)
        cmd.add_argument("repository", type=validate_repo)
        cmd.add_argument("--json", action="store_true", help="Output machine-readable evidence")
        cmd.add_argument("--target", type=validate_branch, help="Target branch for merged PR history (default: repository default)")
        if name == "scan":
            cmd.add_argument("--limit", type=positive_number, default=5)
        else:
            cmd.add_argument("issue", type=positive_number)
    args = parser.parse_args(argv)
    if args.command == "scan" and args.limit > 30:
        parser.error("--limit cannot exceed 30")
    client = GitHub()
    try:
        reports = scan(client, args.repository, args.limit, target=args.target) if args.command == "scan" else [
            check(client, args.repository, args.issue, target=args.target)]
    except (GitHubError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([r.as_dict() for r in reports] if args.command == "scan"
                         else reports[0].as_dict(), indent=2))
    else:
        for report in reports:
            print(f"#{report.issue} [{report.status}] {report.title}")
            print(f"  {report.reason}")
            for item in report.evidence:
                print(f"  PR #{item.number} ({item.state}): {item.url}")
                if item.state == "merged":
                    print(f"    Base: {item.base_ref or 'unknown'}; merge: {item.merge_commit_sha or 'unknown'}")
                    print(f"    Target: {item.target_ref or 'unknown'} @ {item.target_sha or 'unknown'}; ancestry: {item.target_presence}")
            for warning in report.warnings:
                print(f"  Warning: {warning}")
        print("Candidate is not a guarantee; check maintainers' guidance and unlinked work.")
    if args.command == "check":
        return {"candidate": 0, "unknown": 2}.get(reports[0].status, 1)
    # Keep every report available, but don't signal a successful readiness scan
    # when at least one issue could not be classified safely.
    return 2 if any(report.status == "unknown" for report in reports) else 0
