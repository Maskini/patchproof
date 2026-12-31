"""A merged PR is not proof of the fix on a particular target."""
import contextlib
import io
import json
import unittest
from unittest.mock import Mock, patch

from patchproof.cli import main
from patchproof.github import GitHub, GitHubError, validate_branch
from patchproof.guard import check

REPO = "owner/repo"
MERGE = "a" * 40
TIP = "b" * 40
COMMON = "c" * 40


def comparison(status="ahead", common=MERGE, ahead=2, behind=0):
    return {"status": status, "base_commit": {"sha": MERGE},
            "merge_base_commit": {"sha": common},
            "ahead_by": ahead, "behind_by": behind}


def merged_pr(number=131, base="main"):
    return {"number": number, "title": "Fix #129", "state": "closed",
            "merged": True, "html_url": f"https://github.com/{REPO}/pull/{number}",
            "base": {"ref": base, "repo": {"full_name": REPO}},
            "merge_commit_sha": MERGE}


class TargetAncestryTests(unittest.TestCase):
    def setUp(self):
        c = self.client = Mock()
        c.issue.return_value = {"number": 129,
                                "html_url": f"https://github.com/{REPO}/issues/129",
                                "title": "Synthetic", "state": "open", "assignees": []}
        c.timeline.return_value = []
        c.open_prs.return_value = []
        c.search_prs.return_value = [{"number": 131, "title": "Fix #129"}]
        c.pull.return_value = merged_pr()
        c.default_branch.return_value = "main"
        c.branch_tip.return_value = TIP
        c.compare.return_value = comparison()

    def run_check(self, target=None):
        return check(self.client, REPO, 129, target=target)

    def test_correct_ancestry_pinned(self):
        r = self.run_check()
        self.assertEqual(r.status, "existing_work")
        e = r.evidence[0]
        self.assertEqual((e.target_presence, e.target_ref, e.target_sha, e.merge_commit_sha),
                         ("ancestor", "main", TIP, MERGE))
        self.assertEqual(e.base_ref, "main")
        self.client.compare.assert_called_once_with(REPO, MERGE, TIP)
        self.assertIn("not proof", r.reason)

    def test_exact_target_tip(self):
        self.client.branch_tip.return_value = MERGE
        r = self.run_check()
        self.assertEqual(r.evidence[0].target_presence, "ancestor")
        self.client.compare.assert_not_called()

    def test_other_branch_merge_not_on_target(self):
        self.client.pull.return_value = merged_pr(base="release")
        self.client.compare.return_value = comparison("diverged", COMMON, 3, 1)
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.assertEqual(r.evidence[0].target_presence, "not_ancestor")
        self.assertEqual(r.evidence[0].base_ref, "release")
        self.assertIn("not", r.reason.lower())

    def test_other_branch_ancestor_is_still_existing_work(self):
        self.client.pull.return_value = merged_pr(base="release")
        r = self.run_check()
        self.assertEqual(r.status, "existing_work")
        self.assertEqual(r.evidence[0].target_presence, "ancestor")

    def test_matching_base_but_rewritten_history_is_unknown(self):
        self.client.compare.return_value = comparison("behind", TIP, 0, 3)
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.assertEqual(r.evidence[0].target_presence, "not_ancestor")

    def test_explicit_target_branch(self):
        r = self.run_check("release/next")
        self.client.default_branch.assert_not_called()
        self.client.branch_tip.assert_called_once_with(REPO, "release/next")
        self.assertEqual(r.evidence[0].target_ref, "release/next")

    def test_bad_merge_sha_not_compared(self):
        for value in (None, "main", "a" * 39, "g" * 40, True):
            with self.subTest(value=value):
                self.client.pull.return_value = dict(merged_pr(), merge_commit_sha=value)
                r = self.run_check()
                self.assertEqual(r.status, "unknown")
                self.assertEqual(r.evidence[0].target_presence, "unknown")
                self.assertTrue(r.warnings)
        self.client.compare.assert_not_called()

    def test_foreign_pr_base_cannot_prove_ancestry(self):
        self.client.pull.return_value["base"]["repo"]["full_name"] = "foreign/repo"
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.assertEqual(r.evidence[0].target_presence, "unknown")
        self.client.compare.assert_not_called()

    def test_bad_target_tip_and_transport_errors(self):
        self.client.branch_tip.return_value = "main"
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.client.compare.assert_not_called()
        self.client.branch_tip.side_effect = GitHubError("branch unavailable")
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.assertTrue(r.warnings)

    def test_comparison_error_keeps_pr_evidence(self):
        self.client.compare.side_effect = GitHubError("compare unavailable")
        r = self.run_check()
        self.assertEqual(r.status, "unknown")
        self.assertEqual(r.evidence[0].number, 131)
        self.assertTrue(r.warnings)

    def test_malformed_contradictory_comparison_is_unknown(self):
        for data in ({}, comparison("ahead", COMMON, 1, 0),
                     comparison("ahead", MERGE, 0, 1),
                     comparison("identical", MERGE, 0, 0),
                     dict(comparison(), base_commit={"sha": TIP}),
                     comparison("ahead", MERGE, True, 0),
                     comparison("diverged", MERGE, 3, 1)):
            with self.subTest(data=data):
                self.client.compare.return_value = data
                r = self.run_check()
                self.assertEqual(r.status, "unknown")
                self.assertEqual(r.evidence[0].target_presence, "unknown")
                self.assertTrue(r.warnings)

    def test_open_alternative_preserves_existing_work(self):
        self.client.search_prs.return_value += [{"number": 132, "title": "Fix #129"}]
        self.client.pull.side_effect = [merged_pr(), dict(merged_pr(132), state="open", merged=False)]
        self.client.compare.side_effect = GitHubError("unavailable")
        r = self.run_check()
        self.assertEqual(r.status, "existing_work")
        self.assertEqual([e.number for e in r.evidence], [131, 132])
        self.assertTrue(r.warnings)

    def test_target_pinned_once_for_multiple_merged_prs(self):
        self.client.search_prs.return_value += [{"number": 132, "title": "Fix #129"}]
        self.client.pull.side_effect = [merged_pr(), merged_pr(132)]
        r = self.run_check()
        self.assertEqual(r.status, "existing_work")
        self.client.branch_tip.assert_called_once_with(REPO, "main")
        self.assertEqual([e.target_sha for e in r.evidence], [TIP, TIP])

    def test_open_pr_does_not_require_branch_lookup(self):
        self.client.pull.return_value.update(state="open", merged=False)
        r = self.run_check()
        self.assertEqual(r.status, "existing_work")
        self.client.branch_tip.assert_not_called()
        self.client.compare.assert_not_called()

    def test_cli_target_and_exit_unknown(self):
        self.client.compare.return_value = comparison("diverged", COMMON, 3, 1)
        out = io.StringIO()
        with patch("patchproof.cli.GitHub", return_value=self.client), contextlib.redirect_stdout(out):
            rc = main(["check", REPO, "129", "--target", "release/next", "--json"])
        self.assertEqual(rc, 2)
        evidence = json.loads(out.getvalue())["evidence"][0]
        self.assertEqual(evidence["target_ref"], "release/next")
        self.assertEqual(evidence["target_presence"], "not_ancestor")


class GitHubTargetEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = GitHub()
        self.client.run = Mock()

    def test_repository_identity(self):
        self.client.run.return_value = {"full_name": "foreign/repo", "default_branch": "main"}
        with self.assertRaises((ValueError, GitHubError)):
            self.client.default_branch(REPO)

    def test_branch_identity_and_encoding(self):
        self.client.run.return_value = {"name": "release/next", "commit": {"sha": TIP}}
        self.assertEqual(self.client.branch_tip(REPO, "release/next"), TIP)
        self.client.run.assert_called_once_with("api", "repos/owner/repo/branches/release%2Fnext")
        self.client.run.return_value["name"] = "main"
        with self.assertRaises((ValueError, GitHubError)):
            self.client.branch_tip(REPO, "release/next")

    def test_branch_ref_rejects_revision_and_path_expressions(self):
        for ref in ("", "..", "main~1", "main^", "release//next", "/main", "main/",
                    "foo/.hidden", "foo.lock", "@{1}", "main:other", "foo\\bar", "-bad"):
            with self.subTest(ref=ref):
                with self.assertRaises(ValueError):
                    validate_branch(ref)
        self.assertEqual(validate_branch("release/next"), "release/next")

    def test_compare_uses_only_exact_shas(self):
        self.client.run.return_value = comparison()
        self.assertEqual(self.client.compare(REPO, MERGE, TIP), comparison())
        self.client.run.assert_called_once_with("api", f"repos/{REPO}/compare/{MERGE}...{TIP}")
        with self.assertRaises((ValueError, GitHubError)):
            self.client.compare(REPO, "main", TIP)


if __name__ == "__main__":
    unittest.main()
