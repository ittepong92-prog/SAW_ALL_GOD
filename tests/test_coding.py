import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from saw_all_god.mission import MissionStore, Mission, Step, REPOSITORY, run_mission
from saw_all_god.coding import generate, RESERVE, MODEL, build_request

class CodingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=MissionStore(Path(self.tmp.name)/"ledger.sqlite")
        self.addCleanup(self.store.close)
        self.context={"repository":REPOSITORY,"commit":"a"*40,
                      "files":[{"path":"src/example.py","sha":"b"*40,"excerpt":"print(1)"}]}

    def test_one_call_reserved_before_dispatch(self):
        def provider(*args):
            total=self.store.db.execute("SELECT SUM(reserve) FROM god_mission_steps").fetchone()[0]
            self.assertEqual(total, RESERVE)
            return "Proposed code: print(2)"
        with patch("saw_all_god.coding.request_model",side_effect=provider) as call:
            result=generate(self.store,"test-1","change example",self.context,"dummy")
        self.assertEqual(result["state"],"succeeded")
        self.assertEqual(result["answer"],"Proposed code: print(2)")
        self.assertEqual(call.call_count,1)

    def test_budget_prevents_dispatch(self):
        plan=Mission("used",REPOSITORY,(Step("paid","model.call","model",2000000),))
        run_mission(self.store,plan,{"model.call":lambda step:None})
        with patch("saw_all_god.coding.request_model") as call:
            result=generate(self.store,"test-2","change example",self.context,"dummy")
        self.assertEqual(result["reason"],"budget_limit")
        call.assert_not_called()

    def test_model_request_fixed_endpoint_and_bounds(self):
        req=build_request("change example",self.context,"dummy")
        self.assertEqual(req.full_url,"https://api.openai.com/v1/chat/completions")
        import json
        body=json.loads(req.data)
        self.assertEqual(body["model"],MODEL)
        self.assertLessEqual(body["max_completion_tokens"],4096)
        self.assertNotIn("tools",body)

    def test_stop_prevents_model(self):
        self.store.stop()
        with patch("saw_all_god.coding.request_model") as call:
            result=generate(self.store,"test-3","change example",self.context,"dummy")
        self.assertEqual(result["reason"],"owner_stop")
        call.assert_not_called()

    def test_failed_call_not_replayed(self):
        with patch("saw_all_god.coding.request_model",side_effect=TimeoutError) as call:
            generate(self.store,"test-4","change example",self.context,"dummy")
            generate(self.store,"test-4","change example",self.context,"dummy")
        self.assertEqual(call.call_count,1)


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.context={"repository":REPOSITORY,"commit":"a"*40,
                      "files":[{"path":"src/example.py","sha":"b"*40,"excerpt":"print(1)"}]}

    def test_proposal_is_reviewable_and_bound_to_source(self):
        import json
        from saw_all_god.coding import parse_proposal
        proposed=parse_proposal(json.dumps({"path":"src/example.py","content":"print(2)","title":"Update example"}),self.context)
        self.assertEqual(proposed["base_commit"],"a"*40)
        self.assertEqual(proposed["base_blob"],"b"*40)
        self.assertEqual(proposed["content"],"print(2)")

    def test_unselected_or_protected_path_denied(self):
        import json
        from saw_all_god.coding import parse_proposal
        for path in ("../private",".github/workflows/god-ci.yml","src/unselected.py"):
            with self.assertRaises(ValueError):
                parse_proposal(json.dumps({"path":path,"content":"x","title":"Update"}),self.context)
