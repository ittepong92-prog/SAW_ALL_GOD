import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
            self.assertIn("วันนี้ให้ GOD ช่วยอะไร?", body)
            self.assertIn('id="chat-message"', body)
            self.assertIn('id="chat-model"', body)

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
