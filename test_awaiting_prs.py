import io
import json
import unittest
import urllib.error
from unittest import mock

import awaiting_prs


def fake_opener(payload, code=200):
    def _open(req):
        body = json.dumps(payload).encode()
        return io.BytesIO(body) if False else _Resp(body)
    return _open


class _Resp:
    def __init__(self, body):
        self._body = body
    def read(self):
        return self._body
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


def opener_for(sha):
    return fake_opener({"commit": {"sha": sha}})


def opener_404(req):
    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)


def opener_500(req):
    raise urllib.error.HTTPError(req.full_url, 500, "Server Error", {}, None)


class NormalizeTests(unittest.TestCase):
    def test_list_form(self):
        e = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "fix/1", "fork_owner": "me", "sha": "abc"}])
        self.assertEqual(e[0]["fork_repo"], "me/b")
        self.assertEqual(e[0]["sha"], "abc")

    def test_object_form_and_fork_repo_override(self):
        e = awaiting_prs.normalize_entries({"awaiting": [{"repo": "a/b", "branch": "x", "fork_repo": "me/fork"}]})
        self.assertEqual(e[0]["fork_repo"], "me/fork")

    def test_defaults_to_repo(self):
        e = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x"}])
        self.assertEqual(e[0]["fork_repo"], "a/b")

    def test_missing_branch_raises(self):
        with self.assertRaises(ValueError):
            awaiting_prs.normalize_entries([{"repo": "a/b"}])

    def test_bad_repo_raises(self):
        with self.assertRaises(ValueError):
            awaiting_prs.normalize_entries([{"repo": "noslash", "branch": "x"}])


class CheckTests(unittest.TestCase):
    def test_ok_exact_sha(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x", "sha": "a" * 40}])
        r = awaiting_prs.check_entries(entries, opener=opener_for("a" * 40))
        self.assertEqual(r[0]["status"], "OK")

    def test_ok_prefix_sha(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x", "sha": "aaaa"}])
        r = awaiting_prs.check_entries(entries, opener=opener_for("a" * 40))
        self.assertEqual(r[0]["status"], "OK")

    def test_ok_no_expected_sha(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x"}])
        r = awaiting_prs.check_entries(entries, opener=opener_for("b" * 40))
        self.assertEqual(r[0]["status"], "OK")

    def test_mismatch(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x", "sha": "c" * 40}])
        r = awaiting_prs.check_entries(entries, opener=opener_for("a" * 40))
        self.assertEqual(r[0]["status"], "MISMATCH")

    def test_missing(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x"}])
        r = awaiting_prs.check_entries(entries, opener=opener_404)
        self.assertEqual(r[0]["status"], "MISSING")

    def test_error_status(self):
        entries = awaiting_prs.normalize_entries([{"repo": "a/b", "branch": "x"}])
        r = awaiting_prs.check_entries(entries, opener=opener_500)
        self.assertEqual(r[0]["status"], "ERROR")


class MainTests(unittest.TestCase):
    def run_main(self, manifest, opener):
        with mock.patch("sys.stdin", io.StringIO(json.dumps(manifest))):
            return awaiting_prs.main(["-"], opener=opener)

    def test_exit_0_all_ok(self):
        self.assertEqual(self.run_main([{"repo": "a/b", "branch": "x"}], opener_for("a" * 40)), 0)

    def test_exit_1_on_missing(self):
        self.assertEqual(self.run_main([{"repo": "a/b", "branch": "x"}], opener_404), 1)

    def test_exit_1_on_mismatch(self):
        m = [{"repo": "a/b", "branch": "x", "sha": "z" * 40}]
        self.assertEqual(self.run_main(m, opener_for("a" * 40)), 1)

    def test_exit_2_on_api_error(self):
        self.assertEqual(self.run_main([{"repo": "a/b", "branch": "x"}], opener_500), 2)

    def test_token_header(self):
        req = awaiting_prs.build_request("https://example.invalid", token="secret-token")
        self.assertEqual(req.headers.get("Authorization"), "Bearer secret-token")
        req2 = awaiting_prs.build_request("https://example.invalid")
        self.assertIsNone(req2.headers.get("Authorization"))


if __name__ == "__main__":
    unittest.main()
