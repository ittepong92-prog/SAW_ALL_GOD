import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from saw_all_god.github_api import GitHubError
from saw_all_god.mission import MissionStore, REPOSITORY
from saw_all_god.awakening import audit, plan_audit, blob_sha

REF = "a" * 40


class FakeGitHub:
    def __init__(self):
        self.calls = []
        self.missing = set()
        self.denied = set()
        self.corrupt = set()

    def read_file(self, owner, repo, path, ref):
        self.calls.append((owner, repo, path, ref))
        if path in self.denied:
            raise GitHubError("secret error", 403)
        if path in self.missing:
            raise GitHubError("missing", 404)
        text = "Repository data: " + path
        return text, ("0" * 40 if path in self.corrupt else blob_sha(text))


class AwakeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = MissionStore(Path(self.tmp.name) / "mission.db")
        self.addCleanup(self.store.close)
        self.client = FakeGitHub()

    def test_auto_plan_scope_and_fallback(self):
        self.client.missing.add("AGENTS.md")
        result = audit(self.store, self.client, "first", REF, "identity")
        self.assertEqual(result["state"], "succeeded")
        self.assertEqual(result["checks"]["identity"]["path"], "AGENT_PROFILE.md")
        self.assertEqual(result["checks"]["identity"]["state"], "verified")
        self.assertEqual(result["reserved_microusd"], 0)
        self.assertTrue(all(c[0] + "/" + c[1] == REPOSITORY and c[3] == REF for c in self.client.calls))
        self.assertEqual([c[2] for c in self.client.calls], ["AGENTS.md", "AGENT_PROFILE.md"])
        self.assertNotIn("Repository data", repr(result))

    def test_checkpoint_reopen_has_receipts_without_repeat(self):
        result = audit(self.store, self.client, "first", REF, "identity")
        count = len(self.client.calls)
        with MissionStore(Path(self.tmp.name) / "mission.db") as other:
            again = audit(other, self.client, "first", REF, "identity")
        self.assertEqual(result, again)
        self.assertEqual(len(self.client.calls), count)

    def test_invalid_or_model_generated_goal_denied(self):
        for goal in ("../secret", "repo.write", "delete all"):
            with self.assertRaises(ValueError):
                plan_audit("first", REF, goal)
        with self.assertRaises(ValueError):
            plan_audit("first", "main", "all")
        self.assertEqual(self.client.calls, [])

    def test_denial_halts_without_fallback(self):
        self.client.denied.add("AGENTS.md")
        result = audit(self.store, self.client, "first", REF, "all")
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(len(self.client.calls), 1)
        self.assertNotIn("secret error", repr(result))

    def test_corruption_halts_and_never_claims_verified(self):
        self.client.corrupt.add("AGENTS.md")
        result = audit(self.store, self.client, "first", REF, "all")
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(len(self.client.calls), 1)
        self.assertNotEqual(result["checks"]["identity"]["state"], "verified")

    def test_absent_identity_continues_other_checks(self):
        self.client.missing.update(("AGENTS.md", "AGENT_PROFILE.md"))
        result = audit(self.store, self.client, "first", REF, "all")
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["checks"]["identity"]["state"], "missing")
        self.assertEqual(result["checks"]["budget"]["state"], "verified")

    def test_stop_prevents_any_read(self):
        self.store.stop()
        result = audit(self.store, self.client, "first", REF, "all")
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(self.client.calls, [])

    def test_receipt_hash_is_git_blob_hash(self):
        self.assertEqual(blob_sha("hello\n"), hashlib.sha1(b"blob 6\x00hello\n").hexdigest())
