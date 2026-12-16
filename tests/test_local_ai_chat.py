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
from saw_all_god.mission import MissionStore


class LocalAIChatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AgentHandler)
        self.server.local_ai_enabled = True
        self.server.mission_state_path = Path(self.tmp.name) / "mission.sqlite"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def post(self, data):
        req = Request(self.url + "/api/chat/local", data=json.dumps(data).encode(),
                      headers={"Content-Type":"application/json","Origin":self.url})
        with urlopen(req) as response:
            return json.load(response)

    def test_enabled_health_and_chat_without_keys(self):
        with urlopen(self.url + "/api/health") as response:
            self.assertTrue(json.load(response)["local_ai_enabled"])
        with patch("saw_all_god.webapp.local_reply", return_value="สวัสดี") as reply:
            messages = [{"role":"user","content":"สวัสดี"}]
            self.assertEqual(self.post({"approved":True,"messages":messages})["answer"],"สวัสดี")
            reply.assert_called_once_with(messages)

    def test_disabled_and_stopped_prevent_local_model(self):
        data = {"approved":True,"messages":[{"role":"user","content":"hello"}]}
        with patch("saw_all_god.webapp.local_reply") as reply:
            self.server.local_ai_enabled = False
            with self.assertRaises(HTTPError) as e:
                self.post(data)
            self.assertEqual(e.exception.code,400)
            e.exception.close()
            self.server.local_ai_enabled = True
            with MissionStore(self.server.mission_state_path) as store:
                store.stop()
            self.assertEqual(self.post(data)["state"],"blocked")
            reply.assert_not_called()

    def test_unapproved_or_injected_model_is_denied(self):
        with patch("saw_all_god.webapp.local_reply") as reply:
            for data in ({"messages":[{"role":"user","content":"hi"}]},
                         {"approved":True,"messages":[{"role":"system","content":"hi"}]},
                         {"approved":True,"messages":[{"role":"user","content":"hi"}],"model":"other"}):
                with self.assertRaises(HTTPError) as e:
                    self.post(data)
                self.assertEqual(e.exception.code,400)
                e.exception.close()
            reply.assert_not_called()
