import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from saw_all_god.mission import MissionStore, Mission, Step, REPOSITORY, run_mission
from saw_all_god.owner_overview import overview
from saw_all_god.github_api import PublicGitHubClient, GitHubError
from saw_all_god.coding import build_request

class OwnerFirstTests(unittest.TestCase):
    def test_public_adapter_has_no_authorization_and_rejects_writes(self):
        client=PublicGitHubClient()
        with patch("saw_all_god.github_api.URL_OPENER.open") as open_url:
            response=open_url.return_value.__enter__.return_value
            response.read.return_value=b'{"object":{"sha":"abc"}}'
            client.request("GET","/repos/ittepong92-prog/SAW_ALL_GOD/git/ref/heads/main")
            req=open_url.call_args.args[0]
            self.assertNotIn("Authorization",dict(req.header_items()))
            for method,path in [("POST","/repos/ittepong92-prog/SAW_ALL_GOD/pulls"),("GET","/repos/other/repo/git/ref/heads/main"),("GET","/repos/ittepong92-prog/SAW_ALL_GOD/contents/../secret?ref="+"a"*40)]:
                with self.assertRaises(GitHubError):
                    client.request(method,path)
            self.assertEqual(open_url.call_count,1)

    def test_overview_projects_ledger_and_device_without_secrets(self):
        with tempfile.TemporaryDirectory() as root, MissionStore(Path(root)/"ledger.sqlite") as store:
            plan=Mission("example",REPOSITORY,(Step("model","model.call","openai",100000),))
            run_mission(store,plan,{"model.call":lambda step:None})
            with patch("saw_all_god.owner_overview.collect",return_value={"platform":"Windows","python":"3.15","screen":{"status":"not_requested"},"private":"do-not-display"}):
                result=overview(store)
            self.assertEqual(result["state"],"passed")
            self.assertEqual(result["receipts"]["ledger"]["remaining_microusd"],1900000)
            self.assertEqual(result["receipts"]["ledger"]["succeeded"],1)
            self.assertNotIn("do-not-display",json.dumps(result))
            store.stop()
            self.assertEqual(overview(store)["state"],"blocked")

    def test_model_uses_communication_protocol(self):
        req=build_request("test",{"repository":REPOSITORY,"commit":"a"*40,"files":[]},"dummy")
        body=json.loads(req.data)
        self.assertIn("GOD-COMM v1.0",body["messages"][0]["content"])
        self.assertNotIn("dummy",json.dumps(body))
