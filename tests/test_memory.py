import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from saw_all_god.webapp import AgentHandler


class MemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        cls.server.remote_access = False
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def post(self, **extra):
        payload = {"messages": [{"role": "user", "content": "What is the project?"}],
                   "model_base_url": "https://example.com/v1", "model_api_key": "fake-key",
                   "model_name": "test-model", **extra}
        request = Request(self.url + "/api/chat", data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            return json.loads(response.read())

    def test_memory_requires_explicit_approval(self):
        with patch("saw_all_god.model.URL_OPENER.open") as upstream:
            with self.assertRaises(HTTPError) as error:
                self.post(memory_notes=["project is GOD"])
            self.assertEqual(error.exception.code, 400)
            upstream.assert_not_called()

    def test_approved_memory_is_bounded_reference_data(self):
        fake = MagicMock()
        fake.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"GOD"}}]}'
        with patch("saw_all_god.model.URL_OPENER.open", return_value=fake) as upstream:
            self.assertEqual(self.post(memory_approved=True, memory_notes=["project is GOD"]), {"answer": "GOD"})
        sent = json.loads(upstream.call_args.args[0].data)["messages"]
        self.assertIn("reference data", sent[0]["content"])
        self.assertEqual(json.loads(sent[-1]["content"]),
                         {"question": "What is the project?", "memory_notes": ["project is GOD"]})

    def test_bad_memory_rejected_before_network(self):
        invalid = ["not a list", [42], [" "], ["x" * 2001], ["x"] * 5,
                   ["sk-" + "A" * 40], ["-----BEGIN PRIVATE KEY-----"],
                   ["github_pat_" + "a" * 40]]
        with patch("saw_all_god.model.URL_OPENER.open") as upstream:
            for notes in invalid:
                with self.subTest(notes=str(notes)[:30]), self.assertRaises(HTTPError) as error:
                    self.post(memory_approved=True, memory_notes=notes)
                self.assertEqual(error.exception.code, 400)
            upstream.assert_not_called()

    def test_memory_controls_and_script_available(self):
        with urlopen(self.url + "/") as response:
            page = response.read().decode()
            self.assertIn('id="memory-menu"', page)
            self.assertIn('id="memory-enable"', page)
            self.assertIn('src="/memory.js"', page)
        with urlopen(self.url + "/memory.js") as response:
            self.assertEqual(response.status, 200)
            self.assertIn("indexedDB", response.read().decode())
