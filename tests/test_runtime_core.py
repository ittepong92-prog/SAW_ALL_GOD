import tempfile
import unittest
from pathlib import Path

from saw_all_god.tool_router import Capability, Request, ToolRouter, ToolDenied
from saw_all_god.runtime_core import (
    Store, Gateway, Worker, ModelOption, choose_model, github_metadata_adapter,
)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'state.db'
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.req = Request('repo.read', 'owner/repo')
        self.calls = []
        def adapter(req):
            self.calls.append(req)
            return {'untrusted': 'do not store output automatically'}
        self.router = ToolRouter([Capability('github', 'repo.read', 'owner/repo', True)], {'github': adapter})
        self.gateway = Gateway(self.store, self.router)

    def test_gateway_records_intent_and_outcome_without_payload(self):
        self.assertEqual(self.gateway.execute(self.req)['untrusted'], 'do not store output automatically')
        events = self.store.events()
        self.assertEqual([e[0] for e in events], ['started', 'succeeded'])
        self.assertNotIn('do not store', repr(events))

    def test_denied_scope_audited_without_dispatch(self):
        with self.assertRaises(ToolDenied):
            self.gateway.execute(Request('repo.write', 'owner/repo'))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.store.events()[0][0], 'denied')

    def test_persistent_stop_and_revocation(self):
        self.store.revoke('github')
        with Store(self.path) as other:
            with self.assertRaises(ToolDenied):
                Gateway(other, self.router).execute(self.req)
        self.store.stop()
        self.assertTrue(self.store.is_stopped())
        self.assertEqual(self.calls, [])

    def test_stop_blocks_worker_claim(self):
        job = self.store.enqueue(self.req, 'unique')
        self.store.stop()
        self.assertIsNone(Worker(self.store, self.gateway).run_once())
        self.assertEqual(self.store.job_state(job), 'queued')

    def test_durable_job_handoff_and_deduplication(self):
        job = self.store.enqueue(self.req, 'unique')
        self.assertEqual(job, self.store.enqueue(self.req, 'unique'))
        with self.assertRaises(ValueError):
            self.store.enqueue(Request('repo.read', 'owner/other'), 'unique')
        with Store(self.path) as other:
            self.assertEqual(Worker(other, Gateway(other, self.router)).run_once(), job)
        self.assertEqual(self.store.job_state(job), 'succeeded')
        self.assertIsNone(Worker(self.store, self.gateway).run_once())
        self.assertEqual(self.calls, [self.req])

    def test_claim_not_repeated_after_interruption(self):
        job = self.store.enqueue(self.req, 'unique')
        self.assertEqual(self.store.claim()[0], job)
        with Store(self.path) as other:
            self.assertIsNone(other.claim())
            self.assertEqual(other.job_state(job), 'running')

    def test_worker_failure_is_recorded_without_secret_or_retry(self):
        def broken(req):
            raise RuntimeError('SECRET_TEST')
        router = ToolRouter([Capability('github', 'repo.read', 'owner/repo', True)], {'github': broken})
        job = self.store.enqueue(self.req, 'unique')
        Worker(self.store, Gateway(self.store, router)).run_once()
        self.assertEqual(self.store.job_state(job), 'failed')
        self.assertIsNone(self.store.claim())
        self.assertNotIn('SECRET_TEST', repr(self.store.events()))
        self.assertEqual(self.store.learning_summary()['failed'], 1)

    def test_memory_scope_provenance_and_version(self):
        self.store.save_memory('project-a', 'note', 'first', 'owner-note')
        self.store.save_memory('project-a', 'note', 'second', 'owner-note')
        self.assertEqual(self.store.read_memory('project-a', 'note'), ('second', 'owner-note', 2))
        self.assertIsNone(self.store.read_memory('project-b', 'note'))
        self.assertEqual(self.store.events(), [])

    def test_model_selection_respects_verified_budget_and_task(self):
        options = [ModelOption('unknown', 'code', 0, False), ModelOption('expensive', 'code', 10, True), ModelOption('small', 'code', 2, True), ModelOption('chat', 'chat', 0, True)]
        self.assertEqual(choose_model(options, 'code', 3), 'small')
        with self.assertRaises(ToolDenied):
            choose_model(options, 'code', 0)

    def test_github_adapter_uses_fixed_repository_and_no_write(self):
        class Client:
            def get_repository(self, owner, repo):
                return {'full_name': owner + '/' + repo}
        adapter = github_metadata_adapter(Client(), 'owner/repo')
        self.assertEqual(adapter(self.req), {'full_name': 'owner/repo'})
        with self.assertRaises(ToolDenied):
            adapter(Request('repo.read', 'other/repo'))
        with self.assertRaises(ToolDenied):
            adapter(Request('repo.write', 'owner/repo'))


if __name__ == '__main__':
    unittest.main()
