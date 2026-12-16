import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from scripts.local_install import install


class LocalInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.wheel = self.root / 'saw_all_god-0.1.0-py3-none-any.whl'
        self.wheel.write_bytes(b'test wheel')
        self.digest = hashlib.sha256(self.wheel.read_bytes()).hexdigest()
        self.dest = self.root / 'env'

    def test_plan_does_not_install(self):
        with patch('scripts.local_install.venv.EnvBuilder') as builder:
            install(self.wheel, self.digest, self.dest, approved=False)
        builder.assert_not_called()
        self.assertFalse(self.dest.exists())

    def test_hash_mismatch_denied(self):
        with self.assertRaises(ValueError):
            install(self.wheel, '0' * 64, self.dest, approved=True)
        self.assertFalse(self.dest.exists())

    def test_existing_environment_not_overwritten(self):
        self.dest.mkdir()
        with self.assertRaises(ValueError):
            install(self.wheel, self.digest, self.dest, approved=True)

    def test_approved_install_uses_local_wheel_only(self):
        with patch('scripts.local_install.venv.EnvBuilder') as builder, patch('scripts.local_install.subprocess.run') as run:
            install(self.wheel, self.digest, self.dest, approved=True)
        builder.return_value.create.assert_called_once_with(self.dest)
        command = run.call_args.args[0]
        self.assertEqual(command[1:], ['-I', '-m', 'pip', '--isolated', '--disable-pip-version-check', 'install', '--no-index', '--no-deps', str(self.wheel)])
        self.assertTrue(run.call_args.kwargs['check'])
        self.assertFalse(run.call_args.kwargs.get('shell', False))
