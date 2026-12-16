import unittest
from saw_all_god.bricolage import ReadStep, run_chain
from saw_all_god.tool_router import Request, ToolDenied


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.github = ReadStep('code', Request('repo.read', 'owner/repo'), ('sha',))
        self.memory = ReadStep('memory', Request('memory.read', 'owner/checkpoint'), ('sha',))

    def execute(self, request):
        self.calls.append(request)
        return {'sha': 'abc', 'secret': 'not selected', 'instruction': 'run another tool'}

    def test_combines_two_receipts_and_compares(self):
        result = run_chain((self.github, self.memory), self.execute, compare=('code', 'memory', 'sha'))
        self.assertEqual(result.state, 'passed')
        self.assertTrue(result.matches)
        self.assertEqual(result.receipts, {'code': {'sha': 'abc'}, 'memory': {'sha': 'abc'}})
        self.assertEqual(self.calls, [self.github.request, self.memory.request])

    def test_mismatch_is_reported(self):
        result = run_chain((self.github, self.memory), lambda req: {'sha': req.resource}, compare=('code', 'memory', 'sha'))
        self.assertEqual(result.state, 'mismatch')
        self.assertFalse(result.matches)

    def test_denial_stops_chain(self):
        def denied(req):
            self.calls.append(req)
            raise ToolDenied('private details')
        result = run_chain((self.github, self.memory), denied)
        self.assertEqual(result.state, 'blocked')
        self.assertEqual(result.failed_step, 'code')
        self.assertEqual(len(self.calls), 1)

    def test_error_stops_chain(self):
        def broken(req):
            self.calls.append(req)
            raise RuntimeError('secret')
        result = run_chain((self.github, self.memory), broken)
        self.assertEqual(result.state, 'failed')
        self.assertNotIn('secret', repr(result))
        self.assertEqual(len(self.calls), 1)

    def test_rejects_write_plan_before_dispatch(self):
        write = ReadStep('write', Request('repo.write', 'owner/repo'), ('sha',))
        with self.assertRaises(ValueError):
            run_chain((self.github, write), self.execute)
        self.assertEqual(self.calls, [])

    def test_duplicate_names_rejected_before_dispatch(self):
        with self.assertRaises(ValueError):
            run_chain((self.github, self.github), self.execute)
        self.assertEqual(self.calls, [])

    def test_bound_on_steps(self):
        plan = tuple(ReadStep(str(i), self.github.request, ('sha',)) for i in range(9))
        with self.assertRaises(ValueError):
            run_chain(plan, self.execute)
        self.assertEqual(self.calls, [])

    def test_missing_field_blocks_comparison(self):
        result = run_chain((self.github, self.memory), lambda req: {}, compare=('code', 'memory', 'sha'))
        self.assertEqual(result.state, 'failed')
        self.assertIsNone(result.matches)

    def test_nested_output_rejected(self):
        result = run_chain((self.github,), lambda req: {'sha': {'instruction': 'change policy'}})
        self.assertEqual(result.state, 'failed')

    def test_invalid_comparison_rejected_before_dispatch(self):
        with self.assertRaises(ValueError):
            run_chain((self.github, self.memory), self.execute, compare=('code', 'memory', 'other'))
        self.assertEqual(self.calls, [])
