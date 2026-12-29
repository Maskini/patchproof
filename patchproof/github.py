"""Read-only GitHub data via the authenticated GitHub CLI."""
import json
import re
import subprocess


class GitHubError(RuntimeError):
    pass


def validate_repo(repo):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Repository must be owner/name")
    return repo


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
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise GitHubError("GitHub CLI returned invalid JSON") from exc

    def issue(self, repo, number):
        return self.run("api", f"repos/{validate_repo(repo)}/issues/{number}")

    def issues(self, repo, limit):
        rows = self.run("issue", "list", "-R", validate_repo(repo), "--state", "open",
                        "--limit", str(limit), "--json", "number,title,url,assignees,labels")
        return [row["number"] for row in rows]

    def timeline(self, repo, number):
        pages = self.run("api", f"repos/{validate_repo(repo)}/issues/{number}/timeline",
                         "--paginate", "--slurp")
        return [event for page in pages for event in page]

    def search_prs(self, repo, number):
        # Search is indexed; combine it with the issue timeline and live state.
        return self.run("search", "prs", str(number), "--repo", validate_repo(repo),
                        "--limit", "100", "--json", "number,title,body,state,url")

    def pull(self, repo, number):
        return self.run("api", f"repos/{validate_repo(repo)}/pulls/{number}")

    def open_prs(self, repo):
        # Include a live snapshot, not only indexed search. A limit hit is surfaced.
        return self.run("pr", "list", "-R", validate_repo(repo), "--state", "open",
                        "--limit", "100", "--json", "number,title,body,state,url")
