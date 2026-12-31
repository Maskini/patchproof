"""Evidence-based issue readiness; absence of evidence is not proof."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import re

from .github import (GitHubError, issue_url_matches, valid_issue_number,
                     validate_issue_numbers, valid_sha, validate_branch)


@dataclass
class Evidence:
    number: int
    title: str
    url: str
    state: str
    source: str
    base_ref: str | None = None
    merge_commit_sha: str | None = None
    target_ref: str | None = None
    target_sha: str | None = None
    target_presence: str | None = None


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
    # Match the complete repository and issue number, not a suffix of a
    # foreign repository name or the numeric prefix of an identifier.
    owner_repo = re.escape(repo)
    qualified = rf"(?<![\w./-]){owner_repo}#{number}(?!\w)"
    url = rf"(?<![\w./-])https://github\.com/{owner_repo}/issues/{number}(?!\w)"
    local = rf"(?<![\w/])#{number}(?!\w)"
    return bool(re.search(rf"{url}|{qualified}|{local}", text or "", re.IGNORECASE))


def compare_presence(obj, merge_sha, target_sha):
    """Classify immutable SHA comparison; contradictory data is not evidence."""
    status = obj["status"]
    common = obj["merge_base_commit"]["sha"]
    ahead, behind = obj["ahead_by"], obj["behind_by"]
    if (obj["base_commit"]["sha"] != merge_sha or not valid_sha(common)
            or type(ahead) is not int or type(behind) is not int
            or min(ahead, behind) < 0):
        raise ValueError("Invalid commit comparison metadata")
    if status == "ahead" and common == merge_sha and ahead > 0 and behind == 0:
        return "ancestor"
    if (status == "behind" and common == target_sha and ahead == 0 and behind > 0
            or status == "diverged" and common not in {merge_sha, target_sha}
            and ahead > 0 and behind > 0):
        return "not_ancestor"
    raise ValueError("Inconsistent commit comparison")


def check(client, repo, number, target=None):
    if target is not None:
        validate_branch(target)
    if not valid_issue_number(number):
        raise ValueError("Issue number must be a positive integer")
    result = Report(repo, number, f"Issue #{number} (unverified)", "unknown", "",
                    datetime.now(timezone.utc).isoformat(), [], [])
    try:
        issue = client.issue(repo, number)
        if not isinstance(issue, dict):
            raise ValueError("expected an issue object")
        if "pull_request" in issue:
            raise ValueError("requested entity is a pull request, not an issue")
        if (type(issue["number"]) is not int or issue["number"] != number
                or not issue_url_matches(issue["html_url"], repo, number)):
            raise ValueError("unexpected issue identity")
        if not isinstance(issue["title"], str):
            raise ValueError("invalid issue title")
        state = issue["state"]
        if not isinstance(state, str) or state.lower() not in {"open", "closed"}:
            raise ValueError("unexpected issue state")
        assignees = issue["assignees"]
        if not isinstance(assignees, list) or any(
                not isinstance(entry, dict) or not isinstance(entry.get("login"), str)
                or not entry["login"].strip() for entry in assignees):
            raise ValueError("invalid issue assignees")
        result.title = issue["title"]
    except (GitHubError, KeyError, TypeError, AttributeError, ValueError) as exc:
        result.reason = "Issue identity or metadata could not be verified"
        result.warnings.append(f"issue metadata: {exc}")
        return result
    if state.lower() == "closed":
        result.status, result.reason = "closed", "Issue is closed; fix not verified"
        return result

    seen = {}
    target_ref = target
    target_sha = None
    attempted_target = False

    def verify_merged(evidence, obj):
        # Resolve a branch at most once per check and use immutable SHAs thereafter.
        nonlocal target_ref, target_sha, attempted_target
        evidence.target_presence = "unknown"
        evidence.target_ref = target_ref
        try:
            base = obj["base"]
            if base["repo"]["full_name"].lower() != repo.lower():
                raise ValueError("PR base repository does not match")
            evidence.base_ref = validate_branch(base["ref"])
            merge_sha = obj["merge_commit_sha"]
            if not valid_sha(merge_sha):
                raise ValueError("Missing or invalid merged commit SHA")
            evidence.merge_commit_sha = merge_sha
            if not attempted_target:
                attempted_target = True
                if target_ref is None:
                    target_ref = validate_branch(client.default_branch(repo))
                resolved = client.branch_tip(repo, target_ref)
                if not valid_sha(resolved):
                    raise ValueError("Invalid target commit SHA")
                target_sha = resolved
            evidence.target_ref = target_ref
            evidence.target_sha = target_sha
            if target_sha is None:
                raise ValueError("Target branch could not be pinned")
            evidence.target_presence = (
                "ancestor" if merge_sha == target_sha else
                compare_presence(client.compare(repo, merge_sha, target_sha), merge_sha, target_sha)
            )
        except (GitHubError, KeyError, TypeError, AttributeError, ValueError) as exc:
            evidence.target_ref = target_ref
            evidence.target_sha = target_sha
            result.warnings.append(f"PR #{evidence.number} target ancestry: {exc}")

    def record(number, source):
        if number in seen:
            return
        try:
            if not isinstance(number, int) or isinstance(number, bool) or number < 1:
                raise ValueError("invalid PR number")
            obj = client.pull(repo, number)
            expected_url = f"https://github.com/{repo}/pull/{number}"
            if (type(obj["number"]) is not int or obj["number"] != number
                    or obj["html_url"].lower() != expected_url.lower()):
                raise ValueError("unexpected PR identity")
            state = obj["state"].lower()
            merged = obj["merged"]
            if type(merged) is not bool or state not in {"open", "closed"}:
                raise ValueError("unexpected PR state or merged flag")
            if merged and state != "closed":
                raise ValueError("inconsistent merged PR state")
            if not isinstance(obj["title"], str):
                raise ValueError("invalid PR title")
            seen[number] = Evidence(number, obj["title"], obj["html_url"],
                                    "merged" if merged else state, source)
            if merged:
                verify_merged(seen[number], obj)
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
            event_type = event.get("event")
            if not isinstance(event_type, str) or not event_type.strip():
                raise ValueError("missing or malformed timeline event type")
            if event_type != "cross-referenced":
                continue
            related = (event.get("source") or {}).get("issue")
            if not isinstance(related, dict) or not valid_issue_number(related.get("number")):
                raise ValueError("unverified cross-reference source issue")
            if "pull_request" in related:
                url = related.get("html_url")
                match = re.fullmatch(
                    r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)",
                    url or "", re.IGNORECASE,
                )
                if not match:
                    raise ValueError("missing or malformed cross-reference PR URL")
                if match[1].lower() == repo.lower():
                    if type(related["number"]) is not int or related["number"] != int(match[2]):
                        raise ValueError("cross-reference URL and PR number disagree")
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
        source_numbers = set()
        for row in rows:
            try:
                row_number = row["number"]
                title, body = row["title"], row.get("body")
                if (not valid_issue_number(row_number) or not isinstance(title, str)
                        or not title.strip() or (body is not None and not isinstance(body, str))):
                    raise ValueError("malformed PR listing fields")
                if row_number in source_numbers:
                    result.warnings.append(f"{source}: duplicate listing PR #{row_number}")
                source_numbers.add(row_number)
                if "url" in row:
                    expected_url = f"https://github.com/{repo}/pull/{row_number}"
                    if not isinstance(row["url"], str) or row["url"].lower() != expected_url.lower():
                        raise ValueError("PR listing URL does not match requested repository and number")
                if "state" in row and (not isinstance(row["state"], str)
                        or row["state"].lower() not in {"open", "closed", "merged"}):
                    raise ValueError("unexpected PR listing state")
                if explicit_reference(f"{title}\n{body or ''}", repo, number):
                    record(row_number, source)
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                result.warnings.append(f"{source}: malformed record: {exc}")
    result.evidence = list(seen.values())
    if any(item.state == "open" for item in result.evidence):
        result.status, result.reason = "existing_work", "Open PR references this issue"
    elif any(item.target_presence == "ancestor" for item in result.evidence):
        result.status = "existing_work"
        result.reason = "Referenced merge commit is in the pinned target history; not proof of a working fix"
    elif any(item.state == "merged" for item in result.evidence):
        result.status = "unknown"
        result.reason = "Referenced merged PR is not verified in the target history; review manually"
    elif assignees:
        result.status, result.reason = "assigned", "Issue has an assignee"
    elif result.warnings:
        result.status, result.reason = "unknown", "Coverage is incomplete; review manually"
    else:
        result.status, result.reason = "candidate", "No explicit matching open or merged PR found"
    return result


def scan(client, repo, limit, target=None):
    numbers = validate_issue_numbers(client.issues(repo, limit), limit)
    return [check(client, repo, number, target=target) for number in numbers]
