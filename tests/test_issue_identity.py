"""Issue identity and scan coverage regressions (synthetic GitHub responses)."""
import contextlib
import io
import json
import unittest
from unittest.mock import Mock, patch

from patchproof.cli import main
from patchproof.github import GitHub, GitHubError
from patchproof.guard import check, scan


REPO = "owner/repo"


def issue(number=129, **overrides):
    data = {"number": number, "html_url": f"https://github.com/{REPO}/issues/{number}",
            "title": f"Issue {number}", "state": "open", "assignees": []}
    data.update(overrides)
    return data


def client():
    c = Mock()
    c.issue.side_effect = lambda repo, number: issue(number)
    c.issues.return_value = [129, 130, 131]
    c.timeline.return_value = []
    c.search_prs.return_value = []
    c.open_prs.return_value = []
    return c


class IssueIdentityTests(unittest.TestCase):
    def assert_unknown(self, c, data):
        c.issue.side_effect = None
        c.issue.return_value = data
        result = check(c, REPO, 129)
        self.assertEqual(result.status, "unknown")
        self.assertTrue(result.warnings)
        self.assertEqual(result.evidence, [])
        c.timeline.assert_not_called()
        c.open_prs.assert_not_called()
        c.search_prs.assert_not_called()

    def test_issue_number_types_and_identity(self):
        for number in (130, 129.0, True, "129", None):
            with self.subTest(number=number):
                self.assert_unknown(client(), issue() | {"number": number})

    def test_wrong_repository_entity_or_number_rejected(self):
        for url in (
            "https://github.com/other/repo/issues/129",
            "https://github.com/owner/repo/issues/130",
            "https://github.com/owner/repo/pull/129",
            "https://github.com/owner/repo/issues/1290",
            "https://github.com/owner/repo/issues/129/extra",
            "https://github.com.evil.example/owner/repo/issues/129",
            None,
        ):
            with self.subTest(url=url):
                self.assert_unknown(client(), issue(html_url=url))

    def test_non_issue_response_is_unknown(self):
        self.assert_unknown(client(), issue(pull_request={}))

    def test_missing_fields_are_unknown(self):
        for name in ("number", "html_url", "title", "state", "assignees"):
            with self.subTest(name=name):
                row = issue()
                del row[name]
                self.assert_unknown(client(), row)

    def test_invalid_states_are_not_treated_as_closed(self):
        for state in ("unknown", "", None, 1, [], "merged"):
            with self.subTest(state=state):
                self.assert_unknown(client(), issue(state=state))

    def test_invalid_titles_and_assignees(self):
        for data in (issue(title=None), issue(title=42),
                     issue(assignees=None), issue(assignees=""),
                     issue(assignees={}), issue(assignees=[None]),
                     issue(assignees=[{}]), issue(assignees=[{"login": ""}]),
                     issue(assignees=[{"login": 1}])):
            with self.subTest(data=data):
                self.assert_unknown(client(), data)

    def test_non_object_issue_response_is_unknown(self):
        for data in (None, [], "not an issue"):
            with self.subTest(data=data):
                self.assert_unknown(client(), data)

    def test_canonical_case_insensitive_repo_and_closed(self):
        c = client()
        c.issue.side_effect = None
        c.issue.return_value = issue(html_url="https://github.com/OWNER/Repo/issues/129")
        self.assertEqual(check(c, REPO, 129).status, "candidate")
        c.issue.return_value["state"] = "closed"
        self.assertEqual(check(c, REPO, 129).status, "closed")

    def test_partial_scan_preserves_results_after_failed_issue(self):
        c = client()
        c.issue.side_effect = [issue(129), GitHubError("timeout"), issue(131)]
        reports = scan(c, REPO, 3)
        self.assertEqual([r.issue for r in reports], [129, 130, 131])
        self.assertEqual([r.status for r in reports], ["candidate", "unknown", "candidate"])
        self.assertIn("timeout", reports[1].warnings[0])

    def test_partial_scan_preserves_results_after_invalid_issue(self):
        c = client()
        c.issue.side_effect = [issue(129), issue(999), issue(131)]
        reports = scan(c, REPO, 3)
        self.assertEqual([r.status for r in reports], ["candidate", "unknown", "candidate"])
        self.assertEqual([r.issue for r in reports], [129, 130, 131])

    def test_cli_partial_fetch_failure_keeps_json_and_nonzero(self):
        c = client()
        c.issue.side_effect = [issue(129), GitHubError("limited"), issue(131)]
        out, err = io.StringIO(), io.StringIO()
        with patch("patchproof.cli.GitHub", return_value=c):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["scan", REPO, "--limit", "3", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual([r["status"] for r in json.loads(out.getvalue())],
                         ["candidate", "unknown", "candidate"])
        self.assertEqual(err.getvalue(), "")

    def test_scan_invalid_issue_identifiers_are_rejected_before_fetching(self):
        for rows in ({}, "129", [129, 129], [True], [0], [129.0], ["129"], [129, 130, 131, 132]):
            with self.subTest(rows=rows):
                c = client()
                c.issues.return_value = rows
                with self.assertRaises((ValueError, GitHubError)):
                    scan(c, REPO, 3)
                c.issue.assert_not_called()


class IssueListTests(unittest.TestCase):
    @staticmethod
    def list_row(number=129, **overrides):
        row = {"number": number, "url": f"https://github.com/{REPO}/issues/{number}"}
        row.update(overrides)
        return row

    def test_invalid_source_rows_never_count_as_empty_or_valid(self):
        good = self.list_row()
        for bad in (None, {}, "", [None], [{}], [self.list_row(True)],
                    [self.list_row(129.0)], [self.list_row(0)],
                    [self.list_row(url="https://github.com/other/repo/issues/129")],
                    [self.list_row(url="https://github.com/owner/repo/pull/129")],
                    [self.list_row(url="https://github.com/owner/repo/issues/130")],
                    [good, good], [good, self.list_row(130)]):
            with self.subTest(bad=bad):
                g = GitHub()
                g.run = Mock(return_value=bad)
                with self.assertRaises((GitHubError, ValueError)):
                    g.issues(REPO, 1)

    def test_valid_list_and_empty(self):
        g = GitHub()
        g.run = Mock(return_value=[self.list_row(129), self.list_row(130)])
        self.assertEqual(g.issues(REPO, 2), [129, 130])
        g.run.return_value = []
        self.assertEqual(g.issues(REPO, 2), [])


if __name__ == "__main__":
    unittest.main()
