"""Regression cases for exact issue-reference identity."""

import unittest
from unittest.mock import Mock

from patchproof.guard import check, explicit_reference


class ReferenceIdentityTests(unittest.TestCase):
    repo = "owner/repo"
    issue = 129

    def test_foreign_owner_suffix_is_not_a_reference(self):
        for text in (
            "Fixes otherowner/repo#129",
            "Fixes other-owner/repo#129",
            "Fixes other.owner/repo#129",
        ):
            with self.subTest(text=text):
                self.assertFalse(explicit_reference(text, self.repo, self.issue))

    def test_reference_number_cannot_be_prefix_of_word(self):
        for text in (
            "#129abc",
            "owner/repo#129abc",
            "https://github.com/owner/repo/issues/129abc",
            "#129_0",
        ):
            with self.subTest(text=text):
                self.assertFalse(explicit_reference(text, self.repo, self.issue))

    def test_valid_reference_forms_and_punctuation_remain_supported(self):
        for text in (
            "Fixes #129.",
            "(owner/repo#129)",
            "OWNER/REPO#129!",
            "[issue](https://github.com/owner/repo/issues/129#issuecomment-42)",
            "https://github.com/owner/repo/issues/129?label=example",
        ):
            with self.subTest(text=text):
                self.assertTrue(explicit_reference(text, self.repo, self.issue))

    def test_foreign_reference_does_not_mark_merged_pr_as_existing_work(self):
        client = Mock()
        client.issue.return_value = {"number": 129, "html_url": "https://github.com/owner/repo/issues/129",
                                         "title": "Synthetic issue", "state": "open", "assignees": []}
        client.timeline.return_value = []
        client.open_prs.return_value = []
        client.search_prs.return_value = [
            {"number": 131, "title": "Fixes other-owner/repo#129", "body": ""}
        ]
        client.pull.return_value = {
            "number": 131, "title": "Unrelated fix", "state": "closed", "merged": True,
            "html_url": "https://github.com/owner/repo/pull/131",
        }
        report = check(client, self.repo, self.issue)
        self.assertEqual(report.status, "candidate")
        self.assertFalse(report.evidence)
        client.pull.assert_not_called()


if __name__ == "__main__":
    unittest.main()
