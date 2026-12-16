import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from saw_all_god.webapp import AgentHandler
from saw_all_god.mission import MissionStore

class ManagedOpenAITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        self.server.mission_state_path = Path(self.tmp.name) / "mission.sqlite"
        self.server.managed_openai_key = "synthetic-test-key"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.close)
    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
    def post(self, payload=None, origin=True):
        body = payload or {"approved": True, "messages": [{"role": "user", "content": "Hello"}], "request_id": "test-one"}
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = self.url
        with urlopen(Request(self.url + "/api/chat/openai", data=json.dumps(body).encode(), headers=headers)) as response:
            return json.load(response)
    def test_health_indicates_availability_without_key(self):
        with urlopen(self.url + "/api/health") as response:
            raw = response.read()
        self.assertTrue(json.loads(raw)["managed_openai_enabled"])
        self.assertNotIn(b"synthetic-test-key", raw)
    def test_no_key_disables_cloud(self):
        self.server.managed_openai_key = None
        with self.assertRaises(HTTPError) as error:
            self.post()
        self.assertEqual(error.exception.code, 400)
    def test_origin_required(self):
        with self.assertRaises(HTTPError) as error:
            self.post(origin=False)
        self.assertEqual(error.exception.code, 400)
    def test_uses_server_key_and_preserves_budget(self):
        with patch("saw_all_god.managed_openai.request_openai", return_value="Hello from GOD") as call:
            result = self.post()
            self.assertEqual(result["state"], "succeeded")
            self.assertEqual(result["answer"], "Hello from GOD")
            self.assertEqual(result["reserved_microusd"], 100000)
            self.assertEqual(call.call_args.args[1], "synthetic-test-key")
            replay = self.post()
            self.assertEqual(replay["model_calls"], 0)
            call.assert_called_once()
    def test_owner_stop_blocks_before_provider(self):
        with MissionStore(self.server.mission_state_path) as store:
            store.stop()
        with patch("saw_all_god.managed_openai.request_openai") as call:
            self.assertEqual(self.post()["state"], "blocked")
            call.assert_not_called()
    def test_browser_key_is_rejected(self):
        with self.assertRaises(HTTPError) as error:
            self.post({"approved": True, "messages": [{"role": "user", "content": "Hello"}], "request_id": "test-two", "model_api_key": "not-allowed"})
        self.assertEqual(error.exception.code, 400)
    def test_cloud_controls_in_page(self):
        with urlopen(self.url) as response:
            page = response.read().decode()
        self.assertIn('id="public-ai-mode"', page)
