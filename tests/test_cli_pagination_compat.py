"""Ensure legacy gh pagination JSON streams are parsed without losing evidence."""
import json
import subprocess
import unittest
from unittest.mock import patch
from patchproof.github import GitHub, GitHubError

class PaginationCompatibilityTests(unittest.TestCase):
    def timeline(self, output, returncode=0, stderr=""):
        with patch("patchproof.github.subprocess.run",return_value=subprocess.CompletedProcess(
                args=["gh"],returncode=returncode,stdout=output,stderr=stderr)) as proc:
            reply=GitHub().timeline("owner/repo",129)
        self.assertIn("--paginate",proc.call_args.args[0])
        self.assertNotIn("--slurp",proc.call_args.args[0])
        return reply

    def test_multiple_contiguous_pages_retained(self):
        first=[{"event":"commented"}]; second=[{"event":"cross-referenced"}]
        self.assertEqual(self.timeline(json.dumps(first)+json.dumps(second)),first+second)

    def test_whitespace_between_pages_retained(self):
        first=[{"event":"commented"}]; second=[{"event":"cross-referenced"}]
        self.assertEqual(self.timeline(" \n"+json.dumps(first)+"\n \t"+json.dumps(second)+"\n"),first+second)

    def test_empty_page_is_valid(self):
        self.assertEqual(self.timeline("[]\n"),[])

    def test_single_nonempty_page_is_valid(self):
        first=[{"event":"commented"}]
        self.assertEqual(self.timeline(json.dumps(first)),first)

    def test_malformed_stream_rejected(self):
        for raw in ("", " ", "{}", "[{}]\n{", "[{}]\n{}", "[]null", "[]trailing", "null", '"oops"'):
            with self.subTest(raw=raw):
                with self.assertRaises(GitHubError): self.timeline(raw)

    def test_failed_process_rejects_partial_stdout(self):
        with self.assertRaises(GitHubError): self.timeline("[]",1,"network error")

    def test_non_paginated_calls_remain_strict(self):
        with patch("patchproof.github.subprocess.run",return_value=subprocess.CompletedProcess(
            args=["gh"],returncode=0,stdout="{}{}",stderr="")):
            with self.assertRaises(GitHubError): GitHub().issue("owner/repo",129)
