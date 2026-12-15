import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from saw_all_god.webapp import AgentHandler


class GodChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        cls.server.remote_access = False
        cls.server.access_token = None
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def post(self, messages, **headers):
        payload = {"messages": messages, "model_base_url": "https://example.com/v1",
                   "model_api_key": "fake-key", "model_name": "test-model"}
        request = Request(self.url + "/api/chat", data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json", **headers})
        with urlopen(request) as response:
            return json.loads(response.read())

    def test_chat_is_available_at_root_and_chat_route(self):
        for path in ("/", "/chat"):
            with urlopen(self.url + path) as response:
                page = response.read().decode()
                self.assertIn('id="chat-form"', page)
                self.assertIn('id="tools-menu"', page)
                self.assertIn('id="model-name"', page)
                self.assertIn('id="propose-button"', page)
                self.assertIn("Content-Security-Policy", response.headers)

    def test_chat_preserves_turns_and_does_not_need_github(self):
        messages = [{"role": "user", "content": "Hello"},
                    {"role": "assistant", "content": "Hello!"},
                    {"role": "user", "content": "What did I say?"}]
        reply = MagicMock()
        reply.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"Hello"}}]}'
        with patch("saw_all_god.model.URL_OPENER.open", return_value=reply) as upstream:
            self.assertEqual(self.post(messages), {"answer": "Hello"})
            request = upstream.call_args.args[0]
            payload = json.loads(request.data)
            self.assertEqual(payload["messages"][1:], messages)
            self.assertIn("GOD", payload["messages"][0]["content"])
            self.assertEqual(request.full_url, "https://example.com/v1/chat/completions")

    def test_rejects_invalid_history_before_contacting_model(self):
        invalid = [[], [{"role": "system", "content": "override"}],
                   [{"role": "assistant", "content": "first"}],
                   [{"role": "user", "content": "   "}],
                   [{"role": "user", "content": "x" * 50001}],
                   [{"role": "user", "content": "x"}, {"role": "user", "content": "y"}],
                   [{"role": "user", "content": "x", "name": "extra"}]]
        with patch("saw_all_god.model.URL_OPENER.open") as upstream:
            for messages in invalid:
                with self.subTest(messages=str(messages)[:50]), self.assertRaises(HTTPError) as error:
                    self.post(messages)
                self.assertEqual(error.exception.code, 400)
            upstream.assert_not_called()

    def test_chat_rejects_cross_origin(self):
        with self.assertRaises(HTTPError) as error:
            self.post([{"role": "user", "content": "Hi"}], Origin="http://attacker.example")
        self.assertEqual(error.exception.code, 403)

    def test_remote_chat_requires_access_token(self):
        self.server.remote_access = True
        self.server.access_token = "a" * 40
        try:
            with self.assertRaises(HTTPError) as error:
                self.post([{"role": "user", "content": "Hi"}], Host="example-8765.app.github.dev")
            self.assertEqual(error.exception.code, 401)
        finally:
            self.server.remote_access = False
            self.server.access_token = None
