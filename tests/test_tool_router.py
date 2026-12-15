import unittest
from saw_all_god.tool_router import Capability, Request, ToolRouter, ToolDenied


class ToolRouterTests(unittest.TestCase):
    def setUp(self):
        self.request = Request('repo.read', 'owner/repo')
        self.calls = []
        def adapter(request):
            self.calls.append(request)
            return 'receipt'
        self.adapter = adapter

    def capability(self, name='github', **kwargs):
        values = dict(tool_id=name, operation='repo.read', resource='owner/repo', verified=True, priority=10)
        values.update(kwargs)
        return Capability(**values)

    def test_routes_only_verified_exact_scope(self):
        router = ToolRouter([self.capability('unverified', verified=False, priority=0), self.capability('other', resource='owner/other', priority=0), self.capability()], {'github': self.adapter})
        self.assertEqual(router.select(self.request).tool_id, 'github')
        self.assertEqual(self.calls, [])

    def test_missing_adapter_is_not_available(self):
        router = ToolRouter([self.capability()], {})
        with self.assertRaises(ToolDenied):
            router.execute(self.request)

    def test_no_scope_escalation(self):
        router = ToolRouter([self.capability()], {'github': self.adapter})
        for request in [Request('repo.write', 'owner/repo'), Request('repo.read', 'owner/other')]:
            with self.assertRaises(ToolDenied):
                router.execute(request)
        self.assertEqual(self.calls, [])

    def test_dispatch_and_revocation(self):
        router = ToolRouter([self.capability()], {'github': self.adapter})
        self.assertEqual(router.execute(self.request), 'receipt')
        router.revoke('github')
        with self.assertRaises(ToolDenied):
            router.execute(self.request)
        self.assertEqual(self.calls, [self.request])

    def test_stop_denies_dispatch(self):
        router = ToolRouter([self.capability()], {'github': self.adapter})
        router.stop()
        with self.assertRaises(ToolDenied):
            router.execute(self.request)
        self.assertEqual(self.calls, [])

    def test_deterministic_priority_and_tiebreak(self):
        router = ToolRouter([self.capability('z'), self.capability('a'), self.capability('slow', priority=20)], {name: self.adapter for name in ['a', 'z', 'slow']})
        self.assertEqual(router.select(self.request).tool_id, 'a')

    def test_adapter_failure_does_not_fall_back(self):
        def broken(request):
            raise RuntimeError('adapter failed')
        router = ToolRouter([self.capability('a'), self.capability('b')], {'a': broken, 'b': self.adapter})
        with self.assertRaises(RuntimeError):
            router.execute(self.request)
        self.assertEqual(self.calls, [])

    def test_wildcard_scope_not_allowed(self):
        with self.assertRaises(ValueError):
            self.capability(resource='*')

    def test_no_high_risk_operation(self):
        with self.assertRaises(ValueError):
            self.capability(operation='repo.write')


if __name__ == '__main__':
    unittest.main()
