"""Read-only GitHub data via the authenticated GitHub CLI."""
import json
import re
import subprocess
from urllib.parse import quote


class GitHubError(RuntimeError):
    pass


def validate_repo(repo):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Repository must be owner/name")
    return repo


def valid_issue_number(number):
    return type(number) is int and number > 0


def validate_issue_numbers(numbers, limit):
    """Reject ambiguous inventories rather than silently dropping entries."""
    if not isinstance(numbers, list):
        raise GitHubError("Issue inventory is not a list")
    if len(numbers) > limit:
        raise GitHubError("Issue inventory exceeds its requested limit")
    if any(not valid_issue_number(number) for number in numbers):
        raise GitHubError("Issue inventory contains an invalid number")
    if len(numbers) != len(set(numbers)):
        raise GitHubError("Issue inventory contains duplicate numbers")
    return numbers


def issue_url_matches(url, repo, number):
    expected = f"https://github.com/{repo}/issues/{number}"
    return isinstance(url, str) and url.lower() == expected.lower()


def valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def validate_branch(branch):
    # Reject revision expressions and URL/path syntax, not just shell metacharacters.
    if (not isinstance(branch, str) or not branch or branch == "@"
            or branch.startswith(("-", "/")) or branch.endswith(("/", "."))
            or ".." in branch or "@{" in branch
            or any(ord(char) <= 32 or ord(char) == 127 or char in "~^:?*[\\" for char in branch)
            or any(not part or part.startswith(".") or part.endswith(".lock")
                   for part in branch.split("/"))):
        raise ValueError("Target must be a Git branch name")
    return branch


class GitHub:
    def run(self, *args):
        try:
            result = subprocess.run(
                ["gh", *args], capture_output=True, text=True, timeout=60, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitHubError(f"GitHub CLI unavailable: {exc}") from exc
        if result.returncode:
            raise GitHubError(result.stderr.strip() or "GitHub CLI request failed")
        try:
            if "--paginate" in args:
                # gh emits consecutive JSON values (one per response page).
                # Decode the entire stream instead of requiring newer --slurp.
                decoder = json.JSONDecoder()
                pages, pos = [], 0
                output = result.stdout
                while pos < len(output):
                    while pos < len(output) and output[pos] in " \t\r\n":
                        pos += 1
                    if pos == len(output):
                        break
                    page, pos = decoder.raw_decode(output, pos)
                    pages.append(page)
                if not pages:
                    raise GitHubError("GitHub CLI returned no pagination pages")
                return pages
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise GitHubError("GitHub CLI returned invalid JSON") from exc

    def issue(self, repo, number):
        return self.run("api", f"repos/{validate_repo(repo)}/issues/{number}")

    def issues(self, repo, limit):
        rows = self.run("issue", "list", "-R", validate_repo(repo), "--state", "open",
                        "--limit", str(limit), "--json", "number,title,url,assignees,labels")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise GitHubError("Malformed issue inventory")
        numbers = validate_issue_numbers([row.get("number") for row in rows], limit)
        if any(not issue_url_matches(row.get("url"), repo, number)
               for row, number in zip(rows, numbers)):
            raise GitHubError("Issue inventory URL does not match requested repository and number")
        return numbers

    def timeline(self, repo, number):
        pages = self.run("api", f"repos/{validate_repo(repo)}/issues/{number}/timeline",
                         "--paginate")
        # The transport decodes each JSON page into a list of pages.
        # A genuine empty timeline is [[]], not a missing response.
        if (not isinstance(pages, list) or not pages
                or any(not isinstance(page, list) for page in pages)):
            raise GitHubError("Malformed paginated issue timeline")
        return [event for page in pages for event in page]

    def search_prs(self, repo, number):
        # Search is indexed; combine it with the issue timeline and live state.
        return self.run("search", "prs", str(number), "--repo", validate_repo(repo),
                        "--limit", "100", "--json", "number,title,body,state,url")

    def pull(self, repo, number):
        return self.run("api", f"repos/{validate_repo(repo)}/pulls/{number}")

    def default_branch(self, repo):
        obj = self.run("api", f"repos/{validate_repo(repo)}")
        if obj["full_name"].lower() != repo.lower():
            raise GitHubError("Unexpected repository identity")
        return validate_branch(obj["default_branch"])

    def branch_tip(self, repo, branch):
        path = quote(validate_branch(branch), safe="")
        obj = self.run("api", f"repos/{validate_repo(repo)}/branches/{path}")
        sha = obj["commit"]["sha"]
        if obj["name"] != branch or not valid_sha(sha):
            raise GitHubError("Unexpected target branch identity or commit SHA")
        return sha

    def compare(self, repo, base, head):
        if not valid_sha(base) or not valid_sha(head):
            raise ValueError("Compare requires full commit SHAs")
        return self.run("api", f"repos/{validate_repo(repo)}/compare/{base}...{head}")

    def open_prs(self, repo):
        # Include a live snapshot, not only indexed search. A limit hit is surfaced.
        return self.run("pr", "list", "-R", validate_repo(repo), "--state", "open",
                        "--limit", "100", "--json", "number,title,body,state,url")
