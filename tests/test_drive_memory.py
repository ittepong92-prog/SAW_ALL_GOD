import json
import unittest
from unittest.mock import patch
from saw_all_god.drive_memory import DriveMemory, DriveError

ROOT = "root-test"
KNOWLEDGE = "knowledge-test"
LEDGER = "ledger-test"
HEADER = ["id", "created_at_utc", "category", "note", "source"]


class DriveMemoryTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.store = DriveMemory(ROOT, LEDGER, token_provider=lambda: "synthetic-token")

    def request(self, method, url, body=None):
        self.calls.append((method, url, body))
        if "/files/" + ROOT + "?" in url:
            return {"id": ROOT, "name": "GOD_MEMORY_CORE",
                    "mimeType": "application/vnd.google-apps.folder", "trashed": False}
        if "/files/" + KNOWLEDGE + "?" in url:
            return {"id": KNOWLEDGE, "name": "01_KNOWLEDGE", "parents": [ROOT],
                    "mimeType": "application/vnd.google-apps.folder", "trashed": False}
        if "/files/" + LEDGER + "?" in url:
            return {"id": LEDGER, "name": "GOD_MEMORY_LEDGER", "parents": [KNOWLEDGE],
                    "mimeType": "application/vnd.google-apps.spreadsheet", "trashed": False}
        if ":append?" in url:
            return {"updates": {"updatedRows": 1, "updatedRange": "Memory!A3:E3"}}
        if "/values/" in url:
            return {"values": [HEADER, ["id1","2026-12-16T00:00:00Z","knowledge","project unicorn is blue","owner"]]}
        raise AssertionError(url)

    def test_recall_uses_fixed_folder_and_ledger(self):
        with patch.object(self.store, "_request", side_effect=self.request):
            notes = self.store.recall("unicorn project")
        self.assertEqual(notes, ["project unicorn is blue"])
        self.assertTrue(all(method == "GET" for method, _, _ in self.calls))

    def test_append_is_raw_and_never_overwrites_existing_rows(self):
        with patch.object(self.store, "_request", side_effect=self.request):
            receipt = self.store.remember("=unicorn project", "knowledge")
        method, url, body = self.calls[-1]
        self.assertEqual(method, "POST")
        self.assertIn("valueInputOption=RAW", url)
        self.assertIn("insertDataOption=INSERT_ROWS", url)
        self.assertEqual(body["values"][0][3], "=unicorn project")
        self.assertTrue(receipt["id"])

    def test_secret_and_invalid_category_fail_before_access(self):
        with patch.object(self.store, "_request", side_effect=self.request):
            for text, category in [("sk-"+"A"*40, "knowledge"), ("hello","identity"), ("x"*2001,"knowledge")]:
                with self.subTest(category=category), self.assertRaises(ValueError):
                    self.store.remember(text, category)
        self.assertEqual(self.calls, [])

    def test_moved_ledger_is_rejected(self):
        def moved(method, url, body=None):
            if "/files/" + LEDGER + "?" in url:
                return {"id": LEDGER, "name": "GOD_MEMORY_LEDGER", "parents": ["outside"],
                        "mimeType": "application/vnd.google-apps.spreadsheet", "trashed": False}
            if "/files/outside?" in url:
                return {"id":"outside","name":"01_KNOWLEDGE","parents":["other-root"],
                        "mimeType":"application/vnd.google-apps.folder","trashed":False}
            return self.request(method,url,body)
        with patch.object(self.store, "_request", side_effect=moved):
            with self.assertRaises(DriveError):
                self.store.remember("hello", "knowledge")
        self.assertFalse(any(m == "POST" for m, _, _ in self.calls))
