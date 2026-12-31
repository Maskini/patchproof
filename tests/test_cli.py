"""CLI readiness and exit-code regression checks."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from patchproof.cli import main
from patchproof.github import GitHubError


class ScanExitTests(unittest.TestCase):
    def setUp(self):
        self.client_factory = patch("patchproof.cli.GitHub")
        self.addCleanup(self.client_factory.stop)
        self.client = self.client_factory.start().return_value
        self.client.issues.return_value = [129, 130]
        self.client.issue.return_value = {
            "number": 129, "html_url": "https://github.com/owner/repo/issues/129",
            "title": "Synthetic issue", "state": "open", "assignees": []
        }
        self.client.issue.side_effect = lambda repo, number: dict(
            self.client.issue.return_value, number=number,
            html_url=f"https://github.com/{repo}/issues/{number}")
        self.client.timeline.return_value = []
        self.client.open_prs.return_value = []
        self.client.search_prs.return_value = []

    def run_scan(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["scan", "owner/repo", *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_partial_scan_json_preserves_reports_but_fails_closed(self):
        self.client.search_prs.side_effect = [GitHubError("rate limit"), []]
        code, stdout, stderr = self.run_scan("--json")
        reports = json.loads(stdout)
        self.assertEqual([r["status"] for r in reports], ["unknown", "candidate"])
        self.assertIn("rate limit", reports[0]["warnings"][0])
        self.assertEqual(stderr, "")
        self.assertEqual(code, 2)

    def test_unknown_text_scan_fails_closed(self):
        self.client.timeline.side_effect = GitHubError("timeout")
        code, stdout, stderr = self.run_scan()
        self.assertIn("#129 [unknown]", stdout)
        self.assertIn("#130 [unknown]", stdout)
        self.assertIn("timeout", stdout)
        self.assertEqual(stderr, "")
        self.assertEqual(code, 2)

    def test_complete_scan_succeeds_even_if_not_all_candidates(self):
        self.client.issue.side_effect = [
            dict(self.client.issue.return_value, title="Assigned", assignees=[{"login": "dev"}]),
            dict(self.client.issue.return_value, number=130,
                 html_url="https://github.com/owner/repo/issues/130"),
        ]
        code, stdout, stderr = self.run_scan("--json")
        self.assertEqual([r["status"] for r in json.loads(stdout)], ["assigned", "candidate"])
        self.assertEqual(stderr, "")
        self.assertEqual(code, 0)

    def test_empty_scan_succeeds(self):
        self.client.issues.return_value = []
        code, stdout, stderr = self.run_scan("--json")
        self.assertEqual(json.loads(stdout), [])
        self.assertEqual(stderr, "")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
