import tempfile
import unittest
from pathlib import Path
from saw_all_god.mission import Mission, Step, MissionStore, run_mission, MissionBlocked

REPO = "ittepong92-prog/SAW_ALL_GOD"


class MissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "mission.sqlite"
        self.store = MissionStore(self.path)
        self.addCleanup(self.store.close)

    def plan(self, *steps, **kw):
        return Mission("test-mission", REPO, steps, **kw)

    def test_run_and_resume_does_not_repeat_successful_steps(self):
        calls = []
        plan = self.plan(Step("one", "repo.read", "README.md"), Step("two", "repo.read", "pyproject.toml"))
        def read(step):
            calls.append(step.name)
            return {"ok": True}
        report = run_mission(self.store, plan, {"repo.read": read})
        self.assertEqual(report["state"], "succeeded")
        self.assertEqual(calls, ["one", "two"])
        with MissionStore(self.path) as reopened:
            report = run_mission(reopened, plan, {"repo.read": read})
        self.assertEqual(report["state"], "succeeded")
        self.assertEqual(calls, ["one", "two"])

    def test_continue_on_ordinary_failure_without_retry(self):
        calls = []
        plan = self.plan(Step("one", "repo.read", "README.md"), Step("two", "repo.read", "pyproject.toml"))
        def read(step):
            calls.append(step.name)
            if step.name == "one":
                raise OSError("sensitive provider response")
        report = run_mission(self.store, plan, {"repo.read": read})
        self.assertEqual(report["state"], "partial")
        self.assertEqual(calls, ["one", "two"])
        self.assertNotIn("sensitive", repr(report))

    def test_budget_is_reserved_before_call_and_never_exceeds_limit(self):
        calls = []
        plan = self.plan(Step("one", "model.call", "review", 1200000),
                         Step("two", "model.call", "review", 1000000))
        def model(step):
            calls.append(step.name)
        report = run_mission(self.store, plan, {"model.call": model})
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(report["reserved_microusd"], 1200000)
        self.assertEqual(calls, ["one"])

    def test_zero_cost_model_without_quote_is_rejected(self):
        with self.assertRaises(ValueError):
            self.plan(Step("one", "model.call", "review", 0))

    def test_scope_validation_and_immutable_plan(self):
        with self.assertRaises(ValueError):
            Mission("outside", "other/repo", (Step("one", "repo.read", "README.md"),))
        with self.assertRaises(ValueError):
            self.plan(Step("one", "repo.write", "README.md"))
        with self.assertRaises(ValueError):
            self.plan(Step("one", "repo.read", "../secret"))
        run_mission(self.store, self.plan(Step("one", "repo.read", "README.md")), {"repo.read": lambda s: None})
        with self.assertRaises(ValueError):
            run_mission(self.store, self.plan(Step("one", "repo.read", "pyproject.toml")), {"repo.read": lambda s: None})

    def test_stop_persists_and_prevents_new_dispatch(self):
        calls = []
        self.store.stop()
        with MissionStore(self.path) as reopened:
            result = run_mission(reopened, self.plan(Step("one", "repo.read", "README.md")), {"repo.read": calls.append})
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(calls, [])

    def test_unknown_adapter_blocks_without_spend(self):
        report = run_mission(self.store, self.plan(Step("one", "model.call", "review", 1)), {})
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(report["reserved_microusd"], 0)

    def test_interrupted_call_is_not_replayed(self):
        plan = self.plan(Step("one", "model.call", "review", 100))
        def crash(step):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            run_mission(self.store, plan, {"model.call": crash})
        report = run_mission(self.store, plan, {"model.call": lambda s: self.fail("replayed")})
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(report["reserved_microusd"], 100)

    def test_access_denial_halts_remaining_steps(self):
        plan = self.plan(Step("one", "repo.read", "README.md"), Step("two", "repo.read", "pyproject.toml"))
        calls = []
        def denied(step):
            calls.append(step.name)
            raise MissionBlocked("not authorized")
        report = run_mission(self.store, plan, {"repo.read": denied})
        self.assertEqual(report["state"], "blocked")
        self.assertEqual(calls, ["one"])
