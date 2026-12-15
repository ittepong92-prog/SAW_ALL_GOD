import unittest

from saw_all_god.work_cycle import Check, TaskCheckpoint, review


class WorkCycleTests(unittest.TestCase):
    def test_missing_check_is_not_complete(self):
        task = TaskCheckpoint('T1', 'แก้เฉพาะอันใหม่', ('ห้ามแก้อันเดิม',),
                              ('unit', 'review'), 'developer')
        result = review(task, [Check('unit', 'pass', 'test-log')])
        self.assertEqual(result['status'], 'pending')
        self.assertEqual(result['missing'], ['review'])

    def test_all_checks_reported_pass_requires_owner_review(self):
        task = TaskCheckpoint('T1', 'งาน', (), ('unit',), 'tester')
        result = review(task, [Check('unit', 'pass', 'test-log')])
        self.assertEqual(result['status'], 'ready_for_review')
        self.assertEqual(result['lesson_candidates'], [])

    def test_failure_produces_candidate_not_automatic_change(self):
        task = TaskCheckpoint('T1', 'งาน', (), ('unit',), 'developer')
        result = review(task, [Check('unit', 'fail', 'test-log', 'ตรวจ input')])
        self.assertEqual(result['status'], 'needs_revision')
        self.assertEqual(result['lesson_candidates'], [
            {'check': 'unit', 'evidence': 'test-log', 'proposal': 'ตรวจ input'}])

    def test_pass_without_evidence_rejected(self):
        with self.assertRaises(ValueError):
            Check('unit', 'pass', ' ')

    def test_duplicate_check_rejected(self):
        task = TaskCheckpoint('T1', 'งาน', (), ('unit',), 'tester')
        with self.assertRaises(ValueError):
            review(task, [Check('unit', 'pass', 'log1'), Check('unit', 'fail', 'log2')])

    def test_unexpected_check_rejected(self):
        task = TaskCheckpoint('T1', 'งาน', (), ('unit',), 'tester')
        with self.assertRaises(ValueError):
            review(task, [Check('other', 'pass', 'log')])

    def test_checkpoint_round_trip(self):
        task = TaskCheckpoint('T1', 'งานภาษาไทย', ('ไม่ deploy',), ('unit',), 'reviewer')
        self.assertEqual(TaskCheckpoint.from_json(task.to_json()), task)

    def test_unrecognized_role_rejected(self):
        with self.assertRaises(ValueError):
            TaskCheckpoint('T1', 'งาน', (), ('unit',), 'admin')

    def test_no_acceptance_criteria_rejected(self):
        with self.assertRaises(ValueError):
            TaskCheckpoint('T1', 'งาน', (), (), 'tester')


    def test_review_reports_measurable_progress_without_claiming_verification(self):
        task = TaskCheckpoint('T2', 'Review a patch', (),
                              ('unit', 'review', 'integration'), 'tester')
        result = review(task, [Check('review', 'fail', 'review-log', 'fix edge case'),
                               Check('unit', 'pass', 'test-log')])
        self.assertEqual(result['counts'], {'required': 3, 'reported': 2,
                                           'passed': 1, 'failed': 1, 'missing': 1})
        self.assertEqual(result['checks'], [
            {'name': 'unit', 'outcome': 'pass', 'evidence': 'test-log'},
            {'name': 'review', 'outcome': 'fail', 'evidence': 'review-log'},
            {'name': 'integration', 'outcome': 'missing', 'evidence': None},
        ])
        self.assertEqual(result['evidence_status'], 'unverified')
        self.assertEqual(result['status'], 'needs_revision')

    def test_review_with_no_reports_has_zero_progress(self):
        task = TaskCheckpoint('T3', 'Review source', (), ('unit',), 'tester')
        result = review(task, [])
        self.assertEqual(result['counts'], {'required': 1, 'reported': 0,
                                           'passed': 0, 'failed': 0, 'missing': 1})
        self.assertEqual(result['status'], 'pending')
        self.assertEqual(result['evidence_status'], 'unverified')
