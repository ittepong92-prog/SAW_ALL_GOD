"""Regression coverage for provider denials in the bounded web model path."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from saw_all_god.coding import generate, RESERVE
from saw_all_god.mission import MissionStore, REPOSITORY


class ProviderDenialTests(unittest.TestCase):
    def test_denial_is_blocked_and_never_replayed(self):
        for status in (401, 403, 429):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                with MissionStore(Path(tmp) / "ledger.sqlite") as store:
                    context = {"repository": REPOSITORY, "commit": "a"*40,
                               "files": [{"path": "src/example.py", "sha": "b"*40,
                                          "excerpt": "print(1)"}]}
                    stream = io.BytesIO(b"synthetic provider denial")
                    error = HTTPError("https://api.openai.com/v1/chat/completions",
                                      status, "denied", {}, stream)
                    with patch("saw_all_god.coding.URL_OPENER.open", side_effect=error) as call:
                        result = generate(store, "denial", "Review example", context, "dummy")
                        replay = generate(store, "denial", "Review example", context, "dummy")
                    self.assertEqual(result["state"], "blocked")
                    self.assertEqual(result["reason"], "authorization_or_provider_limit")
                    self.assertEqual(result["steps"]["model"], "blocked")
                    self.assertEqual(result["reserved_microusd"], RESERVE)
                    self.assertEqual(result["model_calls"], 0)
                    self.assertEqual(replay["reason"], "prior_denial")
                    self.assertEqual(call.call_count, 1)
                    self.assertTrue(stream.closed)

    def test_ordinary_http_failure_closes_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            with MissionStore(Path(tmp) / "ledger.sqlite") as store:
                context = {"repository": REPOSITORY, "commit": "a"*40,
                           "files": [{"path": "src/example.py", "sha": "b"*40,
                                      "excerpt": "print(1)"}]}
                stream = io.BytesIO(b"synthetic server error")
                error = HTTPError("https://api.openai.com/v1/chat/completions",
                                  500, "error", {}, stream)
                with patch("saw_all_god.coding.URL_OPENER.open", side_effect=error) as call:
                    result = generate(store, "failure", "Review example", context, "dummy")
                self.assertEqual(result["state"], "partial")
                self.assertEqual(result["steps"]["model"], "failed")
                self.assertEqual(result["reserved_microusd"], RESERVE)
                self.assertEqual(call.call_count, 1)
                self.assertTrue(stream.closed)
