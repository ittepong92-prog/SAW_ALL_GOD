import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from saw_all_god.webapp import AgentHandler


class ReleaseAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        self.server.remote_access = False
        self.server.access_token = None
        self.server.mission_state_path = Path(self.tmp.name) / "mission.sqlite"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def post(self, payload, **headers):
        req = Request(self.url + "/api/mission/audit", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", "Origin": self.url, **headers})
        with urlopen(req) as response:
            return json.loads(response.read())

    def test_owner_approved_audit_pins_main_and_uses_metadata_only(self):
        from saw_all_god.awakening import blob_sha
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            client = factory.return_value
            client.repo_path.return_value = "/repos/ittepong92-prog/SAW_ALL_GOD"
            client.request.return_value = {"object": {"sha": "a" * 40}}
            client.read_file.return_value = ("example", blob_sha("example"))
            result = self.post({"approved": True, "goal": "identity", "github_token": "fake-token"})
            self.assertEqual(result["state"], "succeeded")
            self.assertEqual(result["commit"], "a" * 40)
            self.assertEqual(result["reserved_microusd"], 0)
            self.assertNotIn("example", repr(result))
            client.request.assert_called_once_with("GET", "/repos/ittepong92-prog/SAW_ALL_GOD/git/ref/heads/main")
            client.read_file.assert_called_once_with("ittepong92-prog", "SAW_ALL_GOD", "AGENTS.md", "a" * 40)

    def test_no_approval_no_dispatch(self):
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            with self.assertRaises(HTTPError) as err:
                self.post({"goal": "all", "github_token": "fake-token"})
            self.assertEqual(err.exception.code, 400)
            factory.assert_not_called()

    def test_cross_origin_denied(self):
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            with self.assertRaises(HTTPError) as err:
                self.post({"approved": True, "goal": "all", "github_token": "fake-token"},
                          Origin="https://attacker.example")
            self.assertEqual(err.exception.code, 403)
            factory.assert_not_called()

    def test_stop_before_github_access(self):
        from saw_all_god.mission import MissionStore
        with MissionStore(self.server.mission_state_path) as store:
            store.stop()
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            result = self.post({"approved": True, "goal": "all", "github_token": "fake-token"})
            self.assertEqual(result["state"], "blocked")
            factory.assert_not_called()

    def test_dashboard_has_audit_without_new_credential_fields(self):
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.assertIn('id="god-audit"', page)
        self.assertIn('id="github-token"', page)
