import unittest
from saw_all_god.eval_report import summarize_tests

class EvalReportTests(unittest.TestCase):
    def row(self,index,group,passed):
        return {"event":"TEST","index":index,"group":group,"pass":passed}
    def test_counts_and_missing(self):
        report=summarize_tests([self.row(1,"arithmetic",True),self.row(2,"arithmetic",False)],expected_count=3)
        self.assertEqual(report["status"],"partial")
        self.assertEqual(report["passed"],1)
        self.assertEqual(report["observed"],2)
        self.assertEqual(report["missing"],1)
        self.assertEqual(report["groups"]["arithmetic"],{"passed":1,"observed":2})
    def test_duplicate_case_rejected(self):
        with self.assertRaises(ValueError):
            summarize_tests([self.row(1,"baseline",True),self.row(1,"baseline",True)],expected_count=2)
    def test_non_boolean_score_rejected(self):
        with self.assertRaises(ValueError):
            summarize_tests([self.row(1,"baseline","true")],expected_count=1)
    def test_non_test_events_do_not_inflate(self):
        report=summarize_tests([{"event":"END","test_passed":999},self.row(1,"baseline",True)],expected_count=1)
        self.assertEqual(report["status"],"complete")
        self.assertEqual(report["passed"],1)
    def test_invalid_index_rejected(self):
        for idx in (0,2,True):
            with self.assertRaises(ValueError):
                summarize_tests([self.row(idx,"baseline",True)],expected_count=1)
