import unittest
from unittest.mock import Mock
from patchproof.github import GitHubError, validate_repo
from patchproof.guard import check, scan, explicit_reference


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.issue.return_value = {"title": "Fix issue", "state": "open", "assignees": []}
        self.client.timeline.return_value = []
        self.client.open_prs.return_value = []
        self.client.search_prs.return_value = []
        self.client.pull.return_value = {"number": 131, "title": "Fix", "state": "open",
                                         "html_url": "https://github.com/owner/repo/pull/131"}
        self.repo = "owner/repo"

    def test_candidate(self):
        self.assertEqual(check(self.client, self.repo, 129).status, "candidate")

    def test_closed(self):
        self.client.issue.return_value["state"] = "closed"
        self.assertEqual(check(self.client, self.repo, 129).status, "closed")
        self.client.timeline.assert_not_called()

    def test_assigned(self):
        self.client.issue.return_value["assignees"] = [{"login": "dev"}]
        self.assertEqual(check(self.client, self.repo, 129).status, "assigned")

    def test_pr_search(self):
        self.client.search_prs.return_value = [{"number": 131, "title": "Fix", "body": "Closes #129"}]
        self.assertEqual(check(self.client, self.repo, 129).status, "existing_work")

    def test_live_pr_not_indexed(self):
        self.client.open_prs.return_value = [{"number": 131, "title": "Fix", "body": "Fixes #129"}]
        result = check(self.client, self.repo, 129)
        self.assertEqual(result.status, "existing_work")
        self.assertEqual(result.evidence[0].source, "live open PRs")

    def test_merged_timeline(self):
        self.client.timeline.return_value = [{"event": "cross-referenced", "source": {"issue": {
            "number": 131, "pull_request": {}, "html_url": "https://github.com/owner/repo/pull/131"}}}]
        self.client.timeline.return_value[0]["source"]["issue"]["pull_request"] = {"url": "https://api.github.com"}
        self.client.pull.return_value.update(state="closed", merged=True)
        self.assertEqual(check(self.client, self.repo, 129).status, "existing_work")

    def test_error_fails_unknown(self):
        self.client.search_prs.side_effect = GitHubError("rate limit")
        self.assertEqual(check(self.client, self.repo, 129).status, "unknown")

    def test_closed_unmerged_not_blocking(self):
        self.client.search_prs.return_value = [{"number": 131, "title": "Fix #129", "body": ""}]
        self.client.pull.return_value["state"] = "closed"
        self.assertEqual(check(self.client, self.repo, 129).status, "candidate")

    def test_scan(self):
        self.client.issues.return_value = [129, 130]
        self.assertEqual(len(scan(self.client, self.repo, 2)), 2)

    def test_reference_boundaries(self):
        self.assertTrue(explicit_reference("Closes #129", self.repo, 129))
        self.assertTrue(explicit_reference("owner/repo#129", self.repo, 129))
        self.assertTrue(explicit_reference("https://github.com/owner/repo/issues/129", self.repo, 129))
        self.assertFalse(explicit_reference("#1290", self.repo, 129))
        self.assertFalse(explicit_reference("other/repo#129", self.repo, 129))

    def test_validate_repo(self):
        self.assertEqual(validate_repo("owner/repo"), "owner/repo")
        with self.assertRaises(ValueError):
            validate_repo("../repo")

    def test_search_failure_does_not_hide_live_pr(self):
        self.client.open_prs.return_value = [{"number": 131, "title": "Fix #129", "body": ""}]
        self.client.search_prs.side_effect = GitHubError("search unavailable")
        result = check(self.client, self.repo, 129)
        self.assertEqual(result.status, "existing_work")
        self.assertEqual(result.evidence[0].number, 131)
        self.assertTrue(result.warnings)

    def test_timeline_failure_does_not_hide_search_match(self):
        self.client.timeline.side_effect = GitHubError("timeline unavailable")
        self.client.search_prs.return_value = [{"number": 131, "title": "Fix #129", "body": ""}]
        self.assertEqual(check(self.client, self.repo, 129).status, "existing_work")

    def test_live_snapshot_failure_does_not_hide_search_match(self):
        self.client.open_prs.side_effect = GitHubError("list unavailable")
        self.client.search_prs.return_value = [{"number": 131, "title": "Fix #129", "body": ""}]
        self.assertEqual(check(self.client, self.repo, 129).status, "existing_work")

    def test_unavailable_pr_does_not_hide_second_match(self):
        self.client.open_prs.return_value = [
            {"number": 130, "title": "Fix #129", "body": ""},
            {"number": 131, "title": "Fix #129", "body": ""},
        ]
        result = self.client.pull.return_value
        self.client.pull.side_effect = [GitHubError("PR unavailable"), result]
        report = check(self.client, self.repo, 129)
        self.assertEqual(report.status, "existing_work")
        self.assertEqual([item.number for item in report.evidence], [131])
        self.assertTrue(report.warnings)

    def test_null_timeline_source_is_ignored(self):
        self.client.timeline.return_value = [{"event": "commented", "source": None}]
        self.assertEqual(check(self.client, self.repo, 129).status, "candidate")

    def test_malformed_pr_list_fails_closed(self):
        self.client.open_prs.return_value = {"unexpected": True}
        result = check(self.client, self.repo, 129)
        self.assertEqual(result.status, "unknown")
        self.assertTrue(result.warnings)

    def test_malformed_pr_row_preserves_other_matches(self):
        self.client.open_prs.return_value = [
            {"number": 130},
            {"number": 131, "title": "Fix #129", "body": ""},
        ]
        result = check(self.client, self.repo, 129)
        self.assertEqual(result.status, "existing_work")
        self.assertTrue(result.warnings)
