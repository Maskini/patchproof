"""PR evidence must identify the exact requested repository and PR."""
import unittest
from unittest.mock import Mock
from patchproof.guard import check


class PREvidenceIdentityTests(unittest.TestCase):
    def setUp(self):
        c = self.client = Mock()
        c.issue.return_value = {"number": 129, "html_url": "https://github.com/owner/repo/issues/129",
                                         "title": "Synthetic issue", "state": "open", "assignees": []}
        c.timeline.return_value = []
        c.open_prs.return_value = [{"number": 131, "title": "Fix #129", "body": ""}]
        c.search_prs.return_value = []
        self.valid = {"number": 131, "title": "Fix", "state": "closed", "merged": True,
                      "html_url": "https://github.com/owner/repo/pull/131",
                      "merge_commit_sha": "a" * 40,
                      "base": {"ref": "main", "repo": {"full_name": "owner/repo"}}}
        c.default_branch.return_value = "main"
        c.branch_tip.return_value = "a" * 40
        c.pull.return_value = dict(self.valid)

    def verify_unknown(self):
        r = check(self.client, "owner/repo", 129)
        self.assertEqual(r.status, "unknown")
        self.assertEqual(r.evidence, [])
        self.assertTrue(r.warnings)

    def test_exact_repository_and_number_in_pr_url(self):
        for url in ("https://github.com/foreign/repo/pull/131", "https://github.com/owner/repo/pull/132",
                    "https://github.com/owner/repo/issues/131", "https://github.com/owner/repo/pull/1310",
                    "https://github.com/owner/repo/pull/131/files", "https://github.com.evil.example/owner/repo/pull/131"):
            with self.subTest(url=url):
                self.client.pull.return_value = dict(self.valid, html_url=url)
                self.verify_unknown()

    def test_non_boolean_merged_value_is_invalid(self):
        for merged in ("false", "true", 1, [], None):
            with self.subTest(merged=merged):
                self.client.pull.return_value = dict(self.valid, merged=merged)
                self.verify_unknown()

    def test_inconsistent_pr_state_is_invalid_even_when_merged_true(self):
        for state in ("open", "unexpected", None):
            with self.subTest(state=state):
                self.client.pull.return_value = dict(self.valid, state=state)
                self.verify_unknown()

    def test_timeline_url_and_number_must_agree(self):
        self.client.open_prs.return_value = []
        self.client.timeline.return_value = [{"event": "cross-referenced", "source": {"issue": {
            "number": 131, "pull_request": {"url": "https://api.github.com"},
            "html_url": "https://github.com/owner/repo/pull/132"}}}]
        self.verify_unknown()
        self.client.pull.assert_not_called()

    def test_reject_invalid_boolean_or_float_pr_number(self):
        for number in (131.0, True):
            with self.subTest(number=number):
                self.client.pull.return_value = dict(self.valid, number=number)
                self.verify_unknown()

    def test_valid_exact_case_insensitive_repository_is_retained(self):
        self.client.pull.return_value = dict(self.valid, html_url="https://github.com/OWNER/Repo/pull/131")
        r = check(self.client, "owner/repo", 129)
        self.assertEqual(r.status, "existing_work")
        self.assertEqual(r.evidence[0].state, "merged")

    def test_valid_open_and_closed_unmerged_behavior(self):
        for state, expected in (("open", "existing_work"), ("closed", "candidate")):
            with self.subTest(state=state):
                self.client.pull.return_value = dict(self.valid, state=state, merged=False)
                r = check(self.client, "owner/repo", 129)
                self.assertEqual(r.status, expected)
                self.assertEqual(r.evidence[0].state, state)

    def test_bad_match_does_not_hide_second_good_match(self):
        self.client.open_prs.return_value += [{"number": 132, "title": "Fix #129", "body": ""}]
        self.client.pull.side_effect = [dict(self.valid, html_url="https://github.com/foreign/repo/pull/131"),
                                        dict(self.valid, number=132, html_url="https://github.com/owner/repo/pull/132")]
        r = check(self.client, "owner/repo", 129)
        self.assertEqual(r.status, "existing_work")
        self.assertEqual([x.number for x in r.evidence], [132])
        self.assertTrue(r.warnings)

    def test_missing_merged_flag_is_unknown(self):
        del self.client.pull.return_value["merged"]
        self.verify_unknown()

    def test_valid_foreign_timeline_pr_is_ignored(self):
        self.client.open_prs.return_value = []
        self.client.timeline.return_value = [{"event": "cross-referenced", "source": {"issue": {
            "number": 131, "pull_request": {}, "html_url": "https://github.com/other/repo/pull/131"}}}]
        r = check(self.client, "owner/repo", 129)
        self.assertEqual(r.status, "candidate")
        self.assertFalse(r.warnings)
        self.client.pull.assert_not_called()

    def test_timeline_pr_without_identity_is_unknown(self):
        self.client.open_prs.return_value = []
        self.client.timeline.return_value = [{"event": "cross-referenced", "source": {"issue": {
            "number": 131, "pull_request": {}}}}]
        self.verify_unknown()
        self.client.pull.assert_not_called()
