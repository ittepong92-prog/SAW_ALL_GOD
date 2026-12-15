"""Bounded owner-triggered growth review: public source only, no repository writes."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from saw_all_god.awakening import blob_sha
from saw_all_god.mission import MissionStore, MAX_BUDGET
from saw_all_god.coding import RESERVE
from saw_all_god.webapp import AgentHandler

TARGET = "src/saw_all_god/work_cycle.py"
BASE = "a" * 40
SOURCE = "def example():\n    return 1\n"

class GrowthReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        self.server.mission_state_path = Path(self.tmp.name) / "mission.sqlite"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def post(self, **changes):
        data = dict(approved=True, mode="growth", message="work-cycle",
                    request_id="first", model_api_key="synthetic")
        data.update(changes)
        req = Request(self.url + "/api/chat/model", data=json.dumps(data).encode(),
                      headers={"Content-Type": "application/json", "Origin": self.url})
        with urlopen(req) as response:
            return json.load(response)

    def source(self, factory, path=TARGET):
        client = factory.return_value
        client.repo_path.return_value = "/repos/ittepong92-prog/SAW_ALL_GOD"
        client.request.side_effect = lambda method, url: (
            {"object": {"sha": BASE}} if "/ref/heads/main" in url else
            {"tree": [{"path": path, "type": "blob", "mode": "100644",
                       "size": len(SOURCE.encode()), "sha": blob_sha(SOURCE)}],
             "truncated": False})
        client.read_file.return_value = SOURCE, blob_sha(SOURCE)
        return client

    def test_growth_review_uses_public_source_and_shared_budget_once_per_commit(self):
        with patch("saw_all_god.webapp.PublicGitHubClient") as factory, \
             patch("saw_all_god.webapp.GitHubClient") as auth, \
             patch("saw_all_god.coding.request_model", return_value="Add one regression test.") as model:
            client = self.source(factory)
            first = self.post()
            again = self.post(request_id="different")
        self.assertEqual(first["state"], "succeeded")
        self.assertEqual(first["model_calls"], 1)
        self.assertEqual(first["remaining_microusd"], MAX_BUDGET - RESERVE)
        self.assertEqual(first["commit"], BASE)
        self.assertEqual(first["files"][0]["path"], TARGET)
        self.assertNotIn("proposal", first)
        self.assertEqual(again["model_calls"], 0)
        self.assertEqual(again["remaining_microusd"], MAX_BUDGET - RESERVE)
        self.assertEqual(model.call_count, 1)
        auth.assert_not_called()
        client.create_branch.assert_not_called()
        client.put_file.assert_not_called()

    def test_unapproved_or_out_of_scope_never_dispatches(self):
        with patch("saw_all_god.webapp.PublicGitHubClient") as factory, \
             patch("saw_all_god.coding.request_model") as model:
            for fields in ({"approved":False}, {"message":"mission.py"},
                           {"github_token":"not-permitted"}):
                with self.subTest(fields=fields), self.assertRaises(HTTPError) as error:
                    self.post(**fields)
                self.assertEqual(error.exception.code, 400)
            factory.assert_not_called()
            model.assert_not_called()

    def test_owner_stop_prevents_growth(self):
        with MissionStore(self.server.mission_state_path) as store:
            store.stop()
        with patch("saw_all_god.webapp.PublicGitHubClient") as factory, \
             patch("saw_all_god.coding.request_model") as model:
            result = self.post()
        self.assertEqual(result["reason"], "owner_stop")
        factory.assert_not_called()
        model.assert_not_called()

    def test_no_matching_file_means_no_paid_call(self):
        with patch("saw_all_god.webapp.PublicGitHubClient") as factory, \
             patch("saw_all_god.coding.request_model") as model:
            self.source(factory, "docs/OTHER.md")
            with self.assertRaises(HTTPError) as error:
                self.post()
            self.assertEqual(error.exception.code, 400)
            model.assert_not_called()

    def test_growth_button_present(self):
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.assertIn('id="chat-growth"', page)
