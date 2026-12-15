import base64
import json
import os
import stat
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from saw_all_god.memory_store import load_vault, save_vault


def encrypted_record():
    return {
        "version": 1,
        "salt": base64.b64encode(b"s" * 16).decode(),
        "iv": base64.b64encode(b"i" * 12).decode(),
        "ciphertext": base64.b64encode(b"encrypted-payload").decode(),
    }


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.env = patch.dict(os.environ, {
            "SAW_MEMORY_DB_PATH": os.path.join(self.directory.name, "memory.sqlite3"),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.vault_id = str(uuid4())

    def test_saves_only_valid_encrypted_record_locally(self):
        record = encrypted_record()
        self.assertFalse(save_vault(self.vault_id, record))
        loaded, cloud_enabled = load_vault(self.vault_id)
        self.assertEqual(loaded, record)
        self.assertFalse(cloud_enabled)
        database = os.path.join(self.directory.name, "memory.sqlite3")
        self.assertEqual(stat.S_IMODE(os.stat(database).st_mode), 0o600)

    def test_rejects_invalid_vault_ids_and_unencrypted_records(self):
        with self.assertRaisesRegex(ValueError, "UUID"):
            save_vault("not-a-uuid", encrypted_record())
        with self.assertRaisesRegex(ValueError, "encrypted memory record"):
            save_vault(self.vault_id, {"version": 1, "content": "plaintext"})

    def test_cloud_sync_pushes_local_snapshot_and_reports_enabled(self):
        record = encrypted_record()
        with patch("saw_all_god.memory_store._cloud_config", return_value=("https://memory.example", "server-key")), \
             patch("saw_all_god.memory_store._cloud_save") as cloud_save, \
             patch("saw_all_god.memory_store._cloud_load", return_value=None):
            self.assertTrue(save_vault(self.vault_id, record))
            loaded, cloud_enabled = load_vault(self.vault_id)
        self.assertEqual(loaded, record)
        self.assertTrue(cloud_enabled)
        cloud_save.assert_called()

    def test_cloud_newer_snapshot_replaces_local_copy(self):
        local = encrypted_record()
        remote = {**local, "ciphertext": base64.b64encode(b"new encrypted value").decode()}
        with patch("saw_all_god.memory_store._cloud_config", return_value=("https://memory.example", "server-key")), \
             patch("saw_all_god.memory_store._cloud_load", return_value=(9999999999999, remote)), \
             patch("saw_all_god.memory_store._cloud_save"):
            save_vault(self.vault_id, local)
            loaded, cloud_enabled = load_vault(self.vault_id)
        self.assertEqual(loaded, remote)
        self.assertTrue(cloud_enabled)


if __name__ == "__main__":
    unittest.main()
