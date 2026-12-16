import io
import json
import unittest
from unittest.mock import patch

from saw_all_god.local_ai import local_reply, MODEL
from saw_all_god.model import ModelError


class LocalAnswerQualityTests(unittest.TestCase):
    def reply(self, answer, reason="stop"):
        payload = {"model": MODEL, "done": True, "done_reason": reason,
                   "message": {"content": json.dumps({"answer": answer})}}
        with patch("saw_all_god.local_ai.build_opener") as factory:
            factory.return_value.open.return_value = io.BytesIO(json.dumps(payload).encode())
            return local_reply([{"role": "user", "content": "hello"}])

    def test_complete_answer_is_returned(self):
        self.assertEqual(self.reply("พร้อม"), "พร้อม")

    def test_length_limited_answer_is_not_reported_as_complete(self):
        with self.assertRaises(ModelError):
            self.reply("Partial answer", "length")

    def test_answer_over_character_limit_is_not_silently_truncated(self):
        with self.assertRaises(ModelError):
            self.reply("a" * 4001)

    def test_request_after_rejected_answer_can_succeed(self):
        with self.assertRaises(ModelError):
            self.reply("Partial", "length")
        self.assertEqual(self.reply("Ready"), "Ready")
