import unittest
from scripts.risk_merge import eligible, protected_rules, ALLOWLIST

SHA = 'a' * 40
BASE = 'b' * 40
REPO = 'owner/repo'
PATH = sorted(ALLOWLIST)[0]


def pr():
    return {'state': 'open', 'draft': False, 'changed_files': 1,
            'head': {'sha': SHA, 'repo': {'full_name': REPO}},
            'base': {'ref': 'main', 'sha': BASE, 'repo': {'full_name': REPO}}}


def files(path=PATH, status='modified'):
    return [{'filename': path, 'status': status, 'changes': 5}]


def tree(path=PATH, mode='100644'):
    return {'truncated': False, 'tree': [{'path': path, 'mode': mode, 'type': 'blob'}]}


def rules():
    return [{'type': 'pull_request', 'parameters': {'require_code_owner_review': True, 'dismiss_stale_reviews_on_push': True}},
            {'type': 'required_status_checks', 'parameters': {'strict_required_status_checks_policy': True, 'required_status_checks': [{'context': 'god-ci', 'integration_id': 15368}]}},
            {'type': 'non_fast_forward'}, {'type': 'deletion'}]


class RiskMergeTests(unittest.TestCase):
    def test_allowlisted_regular_markdown(self):
        self.assertTrue(eligible(pr(), files(), tree(), REPO, SHA, BASE))

    def test_all_other_paths_require_owner(self):
        for path in ('AGENTS.md', 'src/saw_all_god/model.py', '.github/workflows/god-ci.yml', 'tests/test_model.py', 'docs/BOOTSTRAP_V2.md', 'docs/low-risk/other.md'):
            with self.subTest(path=path):
                self.assertFalse(eligible(pr(), files(path), tree(path), REPO, SHA, BASE))

    def test_rename_deletion_and_symlink_blocked(self):
        for status in ('renamed', 'removed', 'copied'):
            self.assertFalse(eligible(pr(), files(status=status), tree(), REPO, SHA, BASE))
        self.assertFalse(eligible(pr(), files(), tree(mode='120000'), REPO, SHA, BASE))

    def test_mixed_or_incomplete_diff_blocked(self):
        p = pr(); p['changed_files'] = 2
        self.assertFalse(eligible(p, files(), tree(), REPO, SHA, BASE))
        self.assertFalse(eligible(p, files() + files('AGENTS.md'), tree(), REPO, SHA, BASE))

    def test_stale_head_or_base_blocked(self):
        self.assertFalse(eligible(pr(), files(), tree(), REPO, 'c' * 40, BASE))
        self.assertFalse(eligible(pr(), files(), tree(), REPO, SHA, 'c' * 40))

    def test_draft_closed_fork_blocked(self):
        for key, value in [('draft', True), ('state', 'closed')]:
            p = pr(); p[key] = value
            self.assertFalse(eligible(p, files(), tree(), REPO, SHA, BASE))
        p = pr(); p['head']['repo']['full_name'] = 'other/repo'
        self.assertFalse(eligible(p, files(), tree(), REPO, SHA, BASE))

    def test_truncated_tree_and_large_diff_blocked(self):
        t = tree(); t['truncated'] = True
        self.assertFalse(eligible(pr(), files(), t, REPO, SHA, BASE))
        f = files(); f[0]['changes'] = 501
        self.assertFalse(eligible(pr(), f, tree(), REPO, SHA, BASE))

    def test_requires_codeowners_stale_review_strict_ci(self):
        self.assertTrue(protected_rules(rules()))
        self.assertFalse(protected_rules([]))
        r = rules(); r[0]['parameters']['require_code_owner_review'] = False
        self.assertFalse(protected_rules(r))
        r = rules(); r[0]['parameters']['dismiss_stale_reviews_on_push'] = False
        self.assertFalse(protected_rules(r))
        r = rules(); r[1]['parameters']['strict_required_status_checks_policy'] = False
        self.assertFalse(protected_rules(r))
        r = rules(); r[1]['parameters']['required_status_checks'][0]['integration_id'] = None
        self.assertFalse(protected_rules(r))


class ControllerTests(unittest.TestCase):
    def run_controller(self, *, enabled=True, conclusion='success', paths=None, protection=None):
        import json
        import os
        import tempfile
        from unittest.mock import patch
        from scripts import risk_merge
        calls = []
        run = {'event': 'pull_request', 'status': 'completed', 'conclusion': conclusion,
               'head_repository': {'full_name': REPO}, 'head_sha': SHA,
               'path': '.github/workflows/god-ci.yml', 'workflow_id': 1,
               'pull_requests': [{'number': 7}]}
        responses = {'/actions/workflows/god-ci.yml': {'id': 1, 'path': run['path']},
                     '/pulls/7': pr(), '/git/ref/heads/main': {'object': {'sha': BASE}},
                     '/rules/branches/main': rules() if protection is None else protection,
                     '/pulls/7/files?per_page=100': files() if paths is None else paths,
                     '/git/trees/' + SHA + '?recursive=1': tree(), '/pulls/7/merge': {'merged': True}}
        def fake_api(path, payload=None):
            calls.append((path, payload))
            return responses[path]
        with tempfile.TemporaryDirectory() as directory:
            event = os.path.join(directory, 'event.json')
            with open(event, 'w') as f:
                json.dump({'workflow_run': run}, f)
            env = {'GOD_LOW_RISK_AUTOMERGE': 'enabled' if enabled else 'disabled',
                   'GITHUB_EVENT_PATH': event, 'GITHUB_REPOSITORY': REPO, 'GITHUB_SHA': BASE}
            with patch.dict(os.environ, env, clear=True), patch.object(risk_merge, 'api', fake_api):
                result = risk_merge.main()
        return result, calls

    def test_disabled_does_not_call_api(self):
        self.assertEqual(self.run_controller(enabled=False), ('disabled', []))

    def test_failed_ci_does_not_call_api(self):
        result, calls = self.run_controller(conclusion='failure')
        self.assertTrue(result.startswith('blocked'))
        self.assertEqual(calls, [])

    def test_only_matching_head_is_merged(self):
        result, calls = self.run_controller()
        self.assertTrue(result.startswith('merged'))
        self.assertEqual(calls[-1], ('/pulls/7/merge', {'sha': SHA, 'merge_method': 'squash'}))
        self.assertEqual(len([call for call in calls if call[1] is not None]), 1)

    def test_no_merge_when_rules_missing_or_path_disallowed(self):
        for kwargs in ({'protection': []}, {'paths': files('AGENTS.md')}):
            result, calls = self.run_controller(**kwargs)
            self.assertTrue(result.startswith('blocked'))
            self.assertTrue(all(payload is None for _, payload in calls))
