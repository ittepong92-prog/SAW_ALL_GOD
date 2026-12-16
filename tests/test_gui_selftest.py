import unittest
from unittest.mock import patch
from saw_all_god import gui_selftest as g

class GuiTests(unittest.TestCase):
    def setUp(self):
        self.evidence=dict(window=100, foreground=100, hit_root=100, expected_pid=99,
                           hit_pid=99, target=(50,60), cursor=(50,60), visible=True)
    def test_matching_target(self):
        self.assertTrue(g.target_verified(**self.evidence))
    def test_wrong_foreground(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, foreground=200)))
    def test_wrong_window(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, hit_root=200)))
    def test_wrong_process(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, hit_pid=88)))
    def test_moved_cursor(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, cursor=(50,61))))
    def test_invisible(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, visible=False)))
    def test_no_window(self):
        self.assertFalse(g.target_verified(**dict(self.evidence, window=0, foreground=0, hit_root=0)))
    def test_explicit_confirmation(self):
        with patch.object(g,"_run_windows_test",side_effect=AssertionError("must not run")):
            self.assertEqual(g.run()["status"],"not_requested")
            self.assertEqual(g.run(confirmed="true")["status"],"not_requested")
    def test_other_os(self):
        with patch.object(g.platform,"system",return_value="Linux"):
            self.assertEqual(g.run(confirmed=True)["status"],"unsupported")
    def test_sanitized_failure(self):
        with patch.object(g.platform,"system",return_value="Windows"), patch.object(g,"_run_windows_test",side_effect=OSError("private path")):
            self.assertEqual(g.run(confirmed=True),{"status":"unavailable","reason":"selftest_failed"})
    def test_click_and_restore(self):
        self.assertEqual(g.classify(True,True,"restored"),"pass")
    def test_cursor_interruption(self):
        self.assertEqual(g.classify(True,True,"skipped_cursor_changed"),"interrupted")
    def test_failed_restore(self):
        self.assertEqual(g.classify(True,True,"failed"),"failed")
    def test_missing_click(self):
        self.assertEqual(g.classify(True,False,"restored"),"failed")
    def test_blocked(self):
        self.assertEqual(g.classify(False,False,"not_needed"),"blocked")
    def test_unknown_cleanup(self):
        self.assertEqual(g.classify(True,True,"not_needed"),"failed")
