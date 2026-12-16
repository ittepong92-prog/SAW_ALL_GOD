import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch, mock_open

SCRIPT = Path(__file__).resolve().parents[1] / ".devcontainer" / "start_dashboard.py"
spec = importlib.util.spec_from_file_location("god_dashboard_start", SCRIPT)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

class DashboardStartTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch.object(launcher.subprocess, "Popen")
    def test_missing_remote_token_does_not_launch(self, popen):
        self.assertEqual(launcher.main(), 0)
        popen.assert_not_called()

    @patch.dict(os.environ, {"SAW_WEB_ACCESS_TOKEN": "x" * 32}, clear=True)
    @patch.object(launcher, "port_in_use", return_value=True)
    @patch.object(launcher.subprocess, "Popen")
    def test_existing_listener_is_not_replaced(self, popen, port):
        self.assertEqual(launcher.main(), 0)
        popen.assert_not_called()

    @patch.dict(os.environ, {"SAW_WEB_ACCESS_TOKEN": "x" * 32}, clear=True)
    @patch.object(launcher, "port_in_use", return_value=False)
    @patch.object(launcher.shutil, "which", return_value="/usr/local/bin/saw-web")
    @patch.object(launcher, "open_private_log", new_callable=mock_open)
    @patch.object(launcher.subprocess, "Popen")
    def test_valid_setup_launches_remote_mode_without_shell(self, popen, log, which, port):
        self.assertEqual(launcher.main(), 0)
        self.assertEqual(popen.call_args.args[0], ["/usr/local/bin/saw-web", "--remote"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertFalse(popen.call_args.kwargs.get("shell", False))
        self.assertNotIn("x" * 32, str(popen.call_args))
