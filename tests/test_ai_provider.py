from io import BytesIO
import json
import os
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from backend.ai_provider import GeminiError, generate_json


class GeminiProviderTests(unittest.TestCase):
    def test_api_key_is_sent_in_header_not_url(self):
        body = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps({"classifications": []})}]}}
            ]
        }
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(body).encode()
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "test-key-not-a-secret"}),
            patch("backend.ai_provider.load_local_env"),
            patch("backend.ai_provider.urlopen", return_value=response) as urlopen,
        ):
            result = generate_json("test prompt")

        request = urlopen.call_args.args[0]
        self.assertEqual(result, {"classifications": []})
        self.assertNotIn("test-key-not-a-secret", request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key-not-a-secret")

    def test_network_failure_is_reported_without_exposing_key(self):
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "test-key-not-a-secret"}),
            patch("backend.ai_provider.load_local_env"),
            patch("backend.ai_provider.urlopen", side_effect=URLError("offline")),
        ):
            with self.assertRaisesRegex(GeminiError, "network or timeout") as caught:
                generate_json("test prompt")
        self.assertNotIn("test-key-not-a-secret", str(caught.exception))

    def test_missing_key_fails_without_network_request(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("backend.ai_provider.load_local_env"),
            patch("backend.ai_provider.urlopen") as urlopen,
        ):
            with self.assertRaisesRegex(GeminiError, "not configured"):
                generate_json("test prompt")
        urlopen.assert_not_called()

    def test_rate_limit_retries_once_then_returns_structured_result(self):
        body = {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(body).encode()
        rate_limit = HTTPError("https://example.test", 429, "limited", {}, BytesIO(b""))
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}),
            patch("backend.ai_provider.load_local_env"),
            patch("backend.ai_provider.time.sleep"),
            patch("backend.ai_provider.urlopen", side_effect=[rate_limit, response]) as urlopen,
        ):
            result = generate_json("test prompt")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(urlopen.call_count, 2)


if __name__ == "__main__":
    unittest.main()
