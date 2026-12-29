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

    def record(number, source):
        if number in seen:
            return
        try:
            if not isinstance(number, int) or isinstance(number, bool) or number < 1:
                raise ValueError("invalid PR number")
            obj = client.pull(repo, number)
            state = "merged" if obj.get("merged") else obj["state"].lower()
            if obj["number"] != number or state not in {"open", "closed", "merged"}:
                raise ValueError("unexpected PR identity or state")
            seen[number] = Evidence(number, obj["title"], obj["html_url"], state, source)
        except (GitHubError, KeyError, TypeError, AttributeError, ValueError) as exc:
            result.warnings.append(f"{source}: PR #{number}: {exc}")

    def rows_from(source, read):
        try:
            rows = read()
            if not isinstance(rows, list):
                raise ValueError("expected a list")
            return rows
        except (GitHubError, KeyError, TypeError, AttributeError, ValueError) as exc:
            result.warnings.append(f"{source}: {exc}")
            return []

    for event in rows_from("issue timeline", lambda: client.timeline(repo, number)):
        try:
            if event.get("event") != "cross-referenced":
                continue
            related = (event.get("source") or {}).get("issue") or {}
            if related.get("pull_request"):
                url = related.get("html_url") or ""
                if url.lower().startswith(f"https://github.com/{repo}/pull/".lower()):
                    record(related["number"], "issue timeline")
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            result.warnings.append(f"issue timeline: malformed record: {exc}")

    # Evaluate each source independently. Indexed search outages must not
    # discard already acquired live evidence (and vice versa).
    for source, read in (
        ("live open PRs", lambda: client.open_prs(repo)),
        ("GitHub PR search", lambda: client.search_prs(repo, number)),
    ):
        rows = rows_from(source, read)
        if len(rows) >= 100:
            result.warnings.append(f"{source} reached its 100-result limit")
        for row in rows:
            try:
                if explicit_reference(f"{row['title']}\n{row.get('body') or ''}", repo, number):
                    record(row["number"], source)
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                result.warnings.append(f"{source}: malformed record: {exc}")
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
