"""Evidence-based issue readiness; absence of evidence is not proof."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import re

from .github import GitHubError


@dataclass
class Evidence:
    number: int
    title: str
    url: str
    state: str
    source: str


@dataclass
class Report:
    repository: str
    issue: int
    title: str
    status: str
    reason: str
    checked_at: str
    evidence: list
    warnings: list

    def as_dict(self):
        return asdict(self)


def explicit_reference(text, repo, number):
    # Avoid matching #1290, or a foreign repository's explicit reference.
    owner_repo = re.escape(repo)
    qualified = rf"(?:https://github\.com/{owner_repo}/issues/{number}(?!\d)|{owner_repo}#{number}(?!\d))"
    local = rf"(?<![\w/])#{number}(?!\d)"
    return bool(re.search(rf"{qualified}|{local}", text or "", re.IGNORECASE))


def check(client, repo, number):
    issue = client.issue(repo, number)
    result = Report(repo, number, issue["title"], "unknown", "",
                    datetime.now(timezone.utc).isoformat(), [], [])
    if "pull_request" in issue:
        result.reason = "Requested entity is a pull request, not an issue"
        return result
    if issue["state"].lower() != "open":
        result.status, result.reason = "closed", "Issue is already closed"
        return result

    seen = {}
    try:
        for event in client.timeline(repo, number):
            related = event.get("source", {}).get("issue", {})
            if event.get("event") == "cross-referenced" and related.get("pull_request"):
                url = related.get("html_url", "")
                # Only fetch a PR in the requested repository, not an unrelated project.
                if url.lower().startswith(f"https://github.com/{repo}/pull/".lower()):
                    obj = client.pull(repo, related["number"])
                    seen[obj["number"]] = Evidence(obj["number"], obj["title"],
                        obj["html_url"], "merged" if obj.get("merged") else obj["state"].lower(),
                        "issue timeline")
        for source, rows in (("live open PRs", client.open_prs(repo)),
                             ("GitHub PR search", client.search_prs(repo, number))):
            if len(rows) >= 100:
                result.warnings.append(f"{source} reached its 100-result limit")
            for row in rows:
                if explicit_reference(f"{row['title']}\n{row.get('body') or ''}", repo, number):
                    n = row["number"]
                    if n not in seen:
                        obj = client.pull(repo, n)
                        seen[n] = Evidence(n, obj["title"], obj["html_url"],
                            "merged" if obj.get("merged") else obj["state"].lower(), source)
    except GitHubError as exc:
        result.warnings.append(str(exc))
    result.evidence = list(seen.values())
    if any(item.state in {"open", "merged"} for item in result.evidence):
        result.status, result.reason = "existing_work", "Open or merged PR references this issue"
    elif issue.get("assignees"):
        result.status, result.reason = "assigned", "Issue has an assignee"
    elif result.warnings:
        result.status, result.reason = "unknown", "Coverage is incomplete; review manually"
    else:
        result.status, result.reason = "candidate", "No explicit matching open or merged PR found"
    return result


def scan(client, repo, limit):
    return [check(client, repo, number) for number in client.issues(repo, limit)]
