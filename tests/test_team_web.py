import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from saw_all_god.webapp import AgentHandler

class TeamHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        root=Path(cls.tmp.name); (root/'docs').mkdir()
        (root/'docs'/'memory.md').write_text('memory checkpoint is durable')
        for args in [('init',),('add','docs'),('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-m','fixture')]:
            subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),AgentHandler)
        cls.server.team_state_path=root/'state.sqlite';cls.server.team_source_root=root
        cls.server.remote_access=False
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def call(self,payload,headers=None):
        return json.loads(urlopen(Request(self.base+'/api/team',data=json.dumps(payload).encode(),
            headers={'Content-Type':'application/json',**(headers or {})})).read())
    def test_http_workflow(self):
        out=self.call({'action':'research','goal':'memory'})
        self.assertEqual(out['status'],'complete')
        self.assertEqual(out['artifact']['matches'][0]['path'],'docs/memory.md')
        self.assertEqual(self.call({'action':'get','id':out['id']}),out)
        overview=self.call({'action':'overview'})
        self.assertEqual(len(overview['profiles']),5)
        self.assertNotIn('artifact',overview['tasks'][0])
        self.assertEqual(overview['observer']['paid_api_calls'],0)
        self.assertEqual(self.call({'action':'development','goal':'fix','path':'src/code.py'})['status'],'awaiting_client')
        self.assertEqual(self.call({'action':'idea','title':'Voice','source':'https://example.com','category':'audio'})['status'],'proposed')
        self.assertEqual(self.call({'action':'comment','text':'Owner note'})['author'],'owner')
    def test_invalid_actions_and_remote_authorization(self):
        for payload in [{'action':'comment','text':'x','author':'developer'},{'action':'execute','cmd':'whoami'}]:
            with self.assertRaises(HTTPError) as exc: self.call(payload)
            self.assertEqual(exc.exception.code,400)
        self.server.remote_access=True; self.server.access_token='a'*40
        try:
            with self.assertRaises(HTTPError) as exc:
                self.call({'action':'overview'},{'Host':'test-8765.app.github.dev'})
            self.assertEqual(exc.exception.code,401)
        finally: self.server.remote_access=False
    def test_ui_static(self):
        html=urlopen(self.base).read().decode()
        self.assertIn('id="team-desk"',html)
        self.assertIn('id="team-refresh"',html)
