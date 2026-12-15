import base64
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from unittest.mock import patch
from urllib.request import Request, urlopen
from uuid import uuid4

from saw_all_god.github_api import GitHubClient, GitHubError
from saw_all_god.webapp import AgentHandler, repository_name


class WebAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        cls.server.remote_access = False
        cls.server.access_token = None
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_dashboard_serves_content_security_policy(self):
        with urlopen(self.base_url) as response:
            body = response.read().decode()
            self.assertEqual(response.status, 200)
            self.assertIn("Content-Security-Policy", response.headers)
            self.assertIn("ผู้ช่วยดูแล GitHub", body)

    def test_health_endpoint(self):
        with urlopen(f"{self.base_url}/api/health") as response:
            self.assertEqual(json.loads(response.read()), {"status": "ok", "remote_auth_required": False})

    def test_rejects_unexpected_host_header(self):
        request = Request(f"{self.base_url}/api/health", headers={"Host": "127.0.0.1:1234"})
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 403)

    def test_remote_mode_requires_token_and_github_host(self):
        self.server.remote_access = True
        self.server.access_token = "a" * 40
        host = "example-8765.app.github.dev"
        try:
            request = Request(f"{self.base_url}/api/health", headers={"Host": host})
            with self.assertRaises(HTTPError) as raised:
                urlopen(request)
            self.assertEqual(raised.exception.code, 401)

            memory_request = Request(
                f"{self.base_url}/api/memory/load",
                data=b'{"vault_id":"00000000-0000-0000-0000-000000000001"}',
                method="POST",
                headers={"Host": host, "Content-Type": "application/json"},
            )
            with self.assertRaises(HTTPError) as raised:
                urlopen(memory_request)
            self.assertEqual(raised.exception.code, 401)

            request = Request(
                f"{self.base_url}/api/health",
                headers={"Host": host, "X-SAW-Access-Token": self.server.access_token},
            )
            with urlopen(request) as response:
                self.assertEqual(json.loads(response.read()), {"status": "ok", "remote_auth_required": True})

            request = Request(
                f"{self.base_url}/api/health",
                headers={"Host": "attacker.example", "X-SAW-Access-Token": self.server.access_token},
            )
            with self.assertRaises(HTTPError) as raised:
                urlopen(request)
            self.assertEqual(raised.exception.code, 403)
        finally:
            self.server.remote_access = False
            self.server.access_token = None

    def test_rejects_cross_origin_post(self):
        request = Request(
            f"{self.base_url}/api/repos",
            data=b"{}",
            method="POST",
            headers={"Content-Type": "application/json", "Origin": "http://attacker.example"},
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 403)

    def test_proposal_requires_explicit_approval(self):
        request = Request(
            f"{self.base_url}/api/propose",
            data=b'{"approved": false}',
            method="POST",
            headers={"Content-Type": "application/json", "Origin": self.base_url},
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("Explicit approval is required", raised.exception.read().decode())

    def test_memory_vault_api_persists_encrypted_record(self):
        vault_id = str(uuid4())
        record = {
            "version": 1,
            "salt": base64.b64encode(b"s" * 16).decode(),
            "iv": base64.b64encode(b"i" * 12).decode(),
            "ciphertext": base64.b64encode(b"opaque-encrypted-vault").decode(),
        }

        def post(path, payload):
            request = Request(
                f"{self.base_url}{path}",
                data=json.dumps(payload).encode(),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request) as response:
                return json.loads(response.read())

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "SAW_MEMORY_DB_PATH": f"{directory}/memory.sqlite3",
            "SAW_MEMORY_CLOUD_URL": "",
            "SAW_MEMORY_CLOUD_KEY": "",
        }):
            saved = post("/api/memory/save", {"vault_id": vault_id, "record": record})
            loaded = post("/api/memory/load", {"vault_id": vault_id})
        self.assertEqual(saved, {"saved": True, "cloud_enabled": False})
        self.assertEqual(loaded, {"record": record, "cloud_enabled": False})

    def test_ask_forwards_explicit_memory_context_to_model(self):
        payload = {
            "github_token": "fine-grained-test-token",
            "model_base_url": "https://example.com/v1",
            "model_api_key": "test-key",
            "model_name": "test-model",
            "repository": "owner/repo",
            "path": "src/app.py",
            "question": "follow up",
            "memory_context": '[{"question":"Earlier question","answer":"Earlier answer"}]',
        }
        request = Request(
            f"{self.base_url}/api/ask",
            data=json.dumps(payload).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with patch.object(GitHubClient, "get_repository", return_value={"default_branch": "main"}), \
             patch.object(GitHubClient, "read_file", return_value=("print('hello')", "sha")), \
             patch("saw_all_god.webapp.ask_model", return_value="answer") as model_ask, \
             urlopen(request) as response:
            self.assertEqual(json.loads(response.read()), {"answer": "answer"})
        self.assertEqual(model_ask.call_args.kwargs["memory_context"], payload["memory_context"])

    def test_repository_name_requires_owner_and_repo(self):
        self.assertEqual(repository_name("owner/project-name"), ("owner", "project-name"))
        for value in ("owner", "owner/repo/extra", "owner/../repo", "owner/..", "/repo"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                repository_name(value)

    def test_github_repo_path_rejects_dot_segments(self):
        with self.assertRaises(GitHubError):
            GitHubClient.repo_path("owner", "..")


if __name__ == "__main__":
    unittest.main()
