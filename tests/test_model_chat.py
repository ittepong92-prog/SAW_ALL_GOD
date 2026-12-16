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

class ModelChatTests(unittest.TestCase):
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

    def post(self,route,**data):
        req=Request(self.url+route,data=json.dumps(data).encode(),
                    headers={"Content-Type":"application/json","Origin":self.url})
        with urlopen(req) as response:
            return json.load(response)

    def test_model_requires_approval_before_network(self):
        with patch("saw_all_god.webapp.GitHubClient") as client:
            with self.assertRaises(HTTPError) as err:
                self.post("/api/chat/model",message="README",github_token="dummy",model_api_key="dummy",mode="ask",request_id="one")
            self.assertEqual(err.exception.code,400)
            client.assert_not_called()

    def test_code_draft_not_a_write(self):
        content="print(1)"
        with patch("saw_all_god.webapp.GitHubClient") as factory, patch("saw_all_god.coding.request_model") as model:
            client=factory.return_value
            client.repo_path.return_value="/repos/ittepong92-prog/SAW_ALL_GOD"
            client.request.side_effect=[{"object":{"sha":"a"*40}},{"tree":[{"path":"src/example.py","type":"blob","mode":"100644","size":len(content),"sha":blob_sha(content)}],"truncated":False}]
            client.read_file.return_value=(content,blob_sha(content))
            model.return_value=json.dumps({"path":"src/example.py","content":"print(2)","title":"Update example"})
            result=self.post("/api/chat/model",approved=True,message="modify example.py",github_token="dummy",model_api_key="dummy",mode="code",request_id="one")
            self.assertEqual(result["proposal"]["content"],"print(2)")
            self.assertEqual(result["proposal"]["base_commit"],"a"*40)
            client.create_branch.assert_not_called()
            client.put_file.assert_not_called()

    def test_stale_proposal_denied_before_writes(self):
        with patch("saw_all_god.webapp.GitHubClient") as factory:
            client=factory.return_value
            client.request.return_value={"object":{"sha":"c"*40}}
            with self.assertRaises(HTTPError) as err:
                self.post("/api/chat/propose",approved=True,github_token="dummy",proposal={"path":"src/example.py","content":"print(2)","title":"Update","base_commit":"a"*40,"base_blob":"b"*40})
            self.assertEqual(err.exception.code,400)
            client.create_branch.assert_not_called()

    def test_chat_model_button_present(self):
        with urlopen(self.url) as response:
            page=response.read().decode()
        self.assertIn('id="chat-model"',page)
        self.assertIn('id="chat-code"',page)
