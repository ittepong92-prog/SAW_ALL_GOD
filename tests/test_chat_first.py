import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from saw_all_god.webapp import AgentHandler

class ChatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        self.server.mission_state_path = Path(self.tmp.name) / "mission.sqlite"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def post(self, **payload):
        req = Request(self.url + "/api/chat", data=json.dumps(payload).encode(),
                      headers={"Content-Type":"application/json","Origin":self.url})
        with urlopen(req) as response:
            return json.load(response)

    def test_chat_without_repo_or_path(self):
        from saw_all_god.awakening import blob_sha
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            client = factory.return_value
            client.request.side_effect = [
                {"object":{"sha":"a"*40}},
                {"tree":[{"path":"README.md","type":"blob","mode":"100644","size":5,"sha":blob_sha("hello")},
                         {"path":"src/model.py","type":"blob","mode":"100644","size":5,"sha":blob_sha("hello")}],"truncated":False}
            ]
            client.read_file.return_value = ("hello",blob_sha("hello"))
            result = self.post(approved=True, message="README", github_token="dummy")
            self.assertEqual(result["repository"],"ittepong92-prog/SAW_ALL_GOD")
            self.assertEqual(result["commit"],"a"*40)
            self.assertEqual(result["files"][0]["path"],"README.md")
            self.assertEqual(result["model_calls"],0)
            self.assertIn("hello",result["answer"])
            client.read_file.assert_called_once_with("ittepong92-prog","SAW_ALL_GOD","README.md","a"*40)

    def test_no_approval_no_github(self):
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            with self.assertRaises(HTTPError) as error:
                self.post(message="README", github_token="dummy")
            self.assertEqual(error.exception.code,400)
            factory.assert_not_called()

    def test_chat_ui(self):
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.assertIn('id="chat-message"',page)
        self.assertIn('id="chat-send"',page)
        self.assertIn('id="github-token"',page)


    def test_easy_mode_public_chat_before_vault(self):
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.assertIn('id="public-chat" class="panel hidden"',page)
        self.assertIn('id="public-message"',page)
        self.assertIn('id="public-send"',page)
        self.assertIn('id="open-vault"',page)
        self.assertIn('id="vault-lock" class="panel lock-panel hidden"',page)

    def test_public_chat_without_credentials(self):
        with patch("saw_all_god.webapp.PublicGitHubClient") as public, \
             patch("saw_all_god.webapp.discover", return_value={"state":"succeeded","answer":"Public result","model_calls":0}) as discover:
            result = self.post(approved=True, message="README")
            self.assertEqual(result["model_calls"],0)
            self.assertEqual(result["answer"],"Public result")
            discover.assert_called_once_with(public.return_value,"README")

    def test_explicit_other_repo_denied(self):
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            with self.assertRaises(HTTPError) as error:
                self.post(approved=True, message="inspect ittepong92-prog/OTHER", github_token="dummy")
            self.assertEqual(error.exception.code,400)
            factory.assert_not_called()

    def test_stop_prevents_discovery(self):
        from saw_all_god.mission import MissionStore
        with MissionStore(self.server.mission_state_path) as store:
            store.stop()
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            result = self.post(approved=True, message="README", github_token="dummy")
            self.assertEqual(result["state"],"blocked")
            factory.assert_not_called()

    def test_no_sensitive_files_or_symlinks(self):
        from saw_all_god.awakening import blob_sha
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            client = factory.return_value
            client.request.side_effect = [
                {"object":{"sha":"a"*40}},
                {"tree":[{"path":"src/secret.py","type":"blob","mode":"100644","size":5,"sha":blob_sha("hello")},
                         {"path":"src/secret-link.py","type":"blob","mode":"120000","size":5,"sha":blob_sha("hello")}],"truncated":False}
            ]
            result = self.post(approved=True, message="secret", github_token="dummy")
            self.assertEqual(result["files"],[])
            client.read_file.assert_not_called()
