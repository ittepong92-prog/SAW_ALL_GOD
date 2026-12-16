import unittest
from unittest.mock import patch
from saw_all_god import device_diagnostics as d

class DiagnosticTests(unittest.TestCase):
    def test_health_does_not_probe_screen(self):
        with patch.object(d, "_windows_screen", side_effect=AssertionError("unexpected probe")):
            result=d.collect()
        self.assertEqual(result["screen"]["status"], "not_requested")
        self.assertIn("platform", result)
    def test_non_windows_reports_unsupported(self):
        with patch.object(d.platform, "system", return_value="Linux"):
            self.assertEqual(d.collect(include_screen=True)["screen"]["status"], "unsupported")
    def test_explicit_screen_success(self):
        data={"status":"available","width":1920,"height":1080,"monitors":1,"input_desktop_accessible":True}
        with patch.object(d.platform,"system",return_value="Windows"), patch.object(d,"_windows_screen",return_value=data):
            self.assertEqual(d.collect(include_screen=True)["screen"],data)
    def test_probe_error_is_sanitized(self):
        with patch.object(d.platform,"system",return_value="Windows"), patch.object(d,"_windows_screen",side_effect=OSError("private path")):
            result=d.collect(include_screen=True)
        self.assertEqual(result["screen"],{"status":"unavailable","reason":"probe_failed"})
    def test_invalid_screen_metrics(self):
        self.assertFalse(d.valid_metrics(0,1080,1))
        self.assertFalse(d.valid_metrics(1920,-1,1))
        self.assertFalse(d.valid_metrics(1920,1080,0))
        self.assertTrue(d.valid_metrics(1920,1080,1))
    def test_no_private_identifiers(self):
        result=d.collect()
        self.assertEqual(set(result),{"platform","python","screen"})
    def test_screen_requires_explicit_boolean(self):
        with patch.object(d,"_windows_screen",side_effect=AssertionError("unexpected probe")):
            self.assertEqual(d.collect(include_screen="true")["screen"]["status"],"not_requested")
    def test_live_windows_metadata(self):
        if d.platform.system()!="Windows":
            self.skipTest("Windows-only OS integration")
        result=d.collect(include_screen=True)["screen"]
        self.assertIn(result["status"],{"available","unavailable"})
        if result["status"]=="available":
            self.assertTrue(d.valid_metrics(result["width"],result["height"],result["monitors"]))
