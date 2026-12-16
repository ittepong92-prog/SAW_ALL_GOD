import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from saw_all_god.webapp import AgentHandler
from saw_all_god.awakening import blob_sha

class OwnerHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),AgentHandler)
        self.server.mission_state_path=Path(self.tmp.name)/"mission.sqlite"
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.close)
    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
    def post(self,route,data):
        req=Request(self.url+route,data=json.dumps(data).encode(),headers={"Content-Type":"application/json","Origin":self.url})
        with urlopen(req) as response:
            return json.load(response)
    def test_public_chat_without_pat(self):
        with patch("saw_all_god.webapp.PublicGitHubClient") as factory:
            client=factory.return_value
            client.repo_path.return_value="/repos/ittepong92-prog/SAW_ALL_GOD"
            client.request.side_effect=[{"object":{"sha":"a"*40}},{"tree":[{"path":"README.md","type":"blob","mode":"100644","size":5,"sha":blob_sha("hello")}],"truncated":False}]
            client.read_file.return_value=("hello",blob_sha("hello"))
            data=self.post("/api/chat",{"approved":True,"message":"README"})
            self.assertEqual(data["state"],"succeeded")
            factory.assert_called_once_with()
    def test_overview_and_legacy_budget_bypass(self):
        with self.assertRaises(HTTPError) as e:
            self.post("/api/owner/overview",{})
        self.assertEqual(e.exception.code,400)
        e.exception.close()
        result=self.post("/api/owner/overview",{"approved":True})
        self.assertEqual(result["receipts"]["ledger"]["remaining_microusd"],2000000)
        with patch("saw_all_god.webapp.ask_model") as provider:
            with self.assertRaises(HTTPError) as e:
                self.post("/api/ask",{"approved":True})
            self.assertEqual(e.exception.code,400)
            e.exception.close()
            provider.assert_not_called()
    def test_owner_controls_and_vault_script(self):
        with urlopen(self.url) as r:
            html=r.read().decode()
        for name in ("vault-restore-file","vault-restore","vault-export","owner-overview","remember-chat","god-audit"):
            self.assertIn('id="'+name+'"',html)
        with urlopen(self.url+"/vault_store.js") as r:
            self.assertIn(b"writeSnapshot",r.read())
