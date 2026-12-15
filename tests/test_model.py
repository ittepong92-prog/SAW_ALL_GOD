import json
import os
import unittest
from unittest.mock import MagicMock, patch

from saw_all_god.model import MAX_CONTEXT_CHARS, ModelError, ask_model


class AskModelValidationTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "SAW_MODEL_BASE_URL": "https://example.com/v1",
            "SAW_MODEL_API_KEY": "test-key",
            "SAW_MODEL_NAME": "test-model",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_rejects_context_over_limit_before_network_request(self):
        with self.assertRaisesRegex(ModelError, "context limit"):
            ask_model("question", "file.py", "x" * (MAX_CONTEXT_CHARS + 1))

    def test_rejects_non_https_remote_endpoint(self):
        with patch.dict(os.environ, {"SAW_MODEL_BASE_URL": "http://example.com/v1"}):
            with self.assertRaisesRegex(ModelError, "HTTPS"):
                ask_model("question", "file.py", "content")

    def test_rejects_endpoint_with_query_string(self):
        with patch.dict(os.environ, {"SAW_MODEL_BASE_URL": "https://example.com/v1?token=secret"}):
            with self.assertRaisesRegex(ModelError, "endpoint URL"):
                ask_model("question", "file.py", "content")

    def test_rejects_credentials_in_endpoint_url(self):
        with patch.dict(os.environ, {"SAW_MODEL_BASE_URL": "https://user:pass@example.com/v1"}):
            with self.assertRaisesRegex(ModelError, "without credentials"):
                ask_model("question", "file.py", "content")

    def test_sends_agent_profile_as_system_instructions(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"Suggested fix"}}]}'
        with patch("saw_all_god.model.URL_OPENER.open", return_value=response) as open_request:
            answer = ask_model("help", "src/app.py", "print('hello')")
        request = open_request.call_args.args[0]
        payload = json.loads(request.data)
        self.assertIn("Universal Adaptive Intelligence", payload["messages"][0]["content"])
        self.assertEqual(answer, "Suggested fix")


if __name__ == "__main__":
    unittest.main()
