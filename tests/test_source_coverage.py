"""Paginated evidence must not silently collapse malformed pages into no work."""
import unittest
from unittest.mock import Mock
from patchproof.github import GitHub, GitHubError
from patchproof.guard import check

REPO = "owner/repo"

def issue_client():
    c = Mock()
    c.issue.return_value = {"number":129,"html_url":f"https://github.com/{REPO}/issues/129",
                            "title":"Synthetic issue","state":"open","assignees":[]}
    c.timeline.return_value = []
    c.open_prs.return_value = []
    c.search_prs.return_value = []
    c.pull.return_value = {"number":131,"html_url":f"https://github.com/{REPO}/pull/131",
                           "title":"Related", "state":"open","merged":False}
    return c

class SourceCoverageTests(unittest.TestCase):
    def test_paginated_timeline_rejects_malformed_envelopes(self):
        for bad in ({}, [], [None], [""], [{}], [[], {}], {"data":[]}, ""):
            with self.subTest(bad=bad):
                g = GitHub()
                g.run = Mock(return_value=bad)
                with self.assertRaises((GitHubError, ValueError)):
                    g.timeline(REPO, 129)

    def test_paginated_timeline_retains_all_pages(self):
        g = GitHub()
        events = [{"event":"commented"}, {"event":"cross-referenced"}]
        g.run = Mock(return_value=[[events[0]], [events[1]]])
        self.assertEqual(g.timeline(REPO,129), events)
        g.run = Mock(return_value=[[]])
        self.assertEqual(g.timeline(REPO,129),[])

    def test_bad_timeline_envelope_is_unknown(self):
        c = issue_client()
        g = GitHub()
        g.run = Mock(return_value={})
        c.timeline.side_effect = g.timeline
        r = check(c,REPO,129)
        self.assertEqual(r.status,"unknown")
        self.assertTrue(r.warnings)

    def test_bad_timeline_keeps_independent_verified_positive(self):
        c = issue_client()
        g = GitHub()
        g.run = Mock(return_value={})
        c.timeline.side_effect = g.timeline
        c.search_prs.return_value = [{"number":131,"title":"Fix #129"}]
        r = check(c,REPO,129)
        self.assertEqual(r.status,"existing_work")
        self.assertEqual([x.number for x in r.evidence],[131])
        self.assertTrue(r.warnings)

    def test_malformed_timeline_records_not_no_work(self):
        for events in ([{}], [{"event":""}], [{"event":None}],
                       [{"event":"cross-referenced","source":None}],
                       [{"event":"cross-referenced","source":{"issue":{}}}]):
            with self.subTest(events=events):
                c = issue_client()
                c.timeline.return_value = events
                self.assertEqual(check(c,REPO,129).status,"unknown")

    def test_bad_listing_row_not_no_work(self):
        for row in ({"number":0,"title":"Unrelated"},
                    {"number":131,"title":None},
                    {"number":131,"title":"Unrelated","body":["possibly #129"]},
                    {"number":131,"title":"Unrelated","url":"https://github.com/other/repo/pull/131"},
                    {"number":131,"title":"Unrelated","state":"unknown"}):
            with self.subTest(row=row):
                c = issue_client()
                c.open_prs.return_value = [row]
                self.assertEqual(check(c,REPO,129).status,"unknown")

    def test_wrong_listing_url_does_not_establish_work(self):
        c = issue_client()
        c.search_prs.return_value = [{"number":131,"title":"Fix #129",
                                     "url":"https://github.com/other/repo/pull/131"}]
        r = check(c,REPO,129)
        self.assertEqual(r.status,"unknown")
        self.assertEqual(r.evidence,[])
        c.pull.assert_not_called()

    def test_duplicate_listing_rows_warn_on_incomplete_coverage(self):
        c = issue_client()
        c.search_prs.return_value = [{"number":131,"title":"Unrelated"}]*2
        self.assertEqual(check(c,REPO,129).status,"unknown")

    def test_invalid_listing_row_keeps_other_verified_positive(self):
        c = issue_client()
        c.search_prs.return_value = [{"number":0,"title":"Unrelated"},{"number":131,"title":"Fix #129"}]
        r = check(c,REPO,129)
        self.assertEqual(r.status,"existing_work")
        self.assertEqual([x.number for x in r.evidence],[131])
        self.assertTrue(r.warnings)
