import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server import (
    ChatError,
    application,
    get_gemini_reply,
    load_env_file,
    validate_messages,
)


class EnvironmentFileTests(unittest.TestCase):
    def test_loads_values_without_overriding_existing_environment(self):
        with TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text(
                'GEMINI_API_KEY="file-key"\nGEMINI_MODEL=test-model\n',
                encoding="utf-8",
            )
            with patch.dict(
                os.environ, {"GEMINI_API_KEY": "existing-key"}, clear=True
            ):
                load_env_file(env_file)

                self.assertEqual(os.environ["GEMINI_API_KEY"], "existing-key")
                self.assertEqual(os.environ["GEMINI_MODEL"], "test-model")


class ValidateMessagesTests(unittest.TestCase):
    def test_maps_assistant_history_to_gemini_model_role(self):
        contents = validate_messages(
            {
                "messages": [
                    {"role": "user", "text": "I like design."},
                    {"role": "assistant", "text": "What kind of design?"},
                    {"role": "user", "text": "Product design."},
                ]
            }
        )

        self.assertEqual(
            [message["role"] for message in contents], ["user", "model", "user"]
        )
        self.assertEqual(contents[-1]["parts"], [{"text": "Product design."}])

    def test_rejects_empty_or_non_user_latest_message(self):
        for messages in ([], [{"role": "assistant", "text": "Hello"}]):
            with self.subTest(messages=messages):
                with self.assertRaises(ChatError):
                    validate_messages({"messages": messages})

    def test_rejects_excessive_history(self):
        messages = [{"role": "user", "text": "Question"}] * 13
        with self.assertRaisesRegex(ChatError, "conversation is too long"):
            validate_messages({"messages": messages})


class GeminiReplyTests(unittest.TestCase):
    def test_requires_an_api_key(self):
        contents = [{"role": "user", "parts": [{"text": "How do I start?"}]}]
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ChatError, "GEMINI_API_KEY"):
                get_gemini_reply(contents)

    def test_extracts_reply_and_uses_configured_api_key(self):
        contents = [{"role": "user", "parts": [{"text": "How do I start?"}]}]
        response = io.BytesIO(
            json.dumps(
                {
                    "candidates": [
                        {"content": {"parts": [{"text": "Try a small project."}]}}
                    ]
                }
            ).encode("utf-8")
        )
        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "test-model"},
            clear=False,
        ):
            with patch("server.urlopen", return_value=response) as urlopen:
                reply = get_gemini_reply(contents)

        self.assertEqual(reply, "Try a small project.")
        self.assertIn("models/test-model:generateContent", urlopen.call_args.args[0].full_url)
        self.assertIn("key=test-key", urlopen.call_args.args[0].full_url)


class ApplicationTests(unittest.TestCase):
    def test_chat_endpoint_returns_validation_error_for_invalid_json(self):
        response_data = {}

        def start_response(status, headers):
            response_data["status"] = status
            response_data["headers"] = headers
            response_data["headers"] = headers

        result = application(
            {
                "REQUEST_METHOD": "POST",
                "PATH_INFO": "/api/chat",
                "CONTENT_LENGTH": "1",
                "wsgi.input": io.BytesIO(b"{"),
            },
            start_response,
        )

        self.assertEqual(response_data["status"], "400 Bad Request")
        self.assertEqual(json.loads(result[0]), {"error": "Request body must be valid JSON."})

    def test_homepage_serves_the_frontend(self):
        response_data = {}

        def start_response(status, headers):
            response_data["status"] = status
            response_data["headers"] = headers

        result = application(
            {"REQUEST_METHOD": "GET", "PATH_INFO": "/"},
            start_response,
        )

        self.assertEqual(response_data["status"], "200 OK")
        self.assertIn(b"Career Compass", result[0])

    def test_chat_endpoint_reports_missing_api_key(self):
        body = json.dumps(
            {"messages": [{"role": "user", "text": "What career might suit me?"}]}
        ).encode("utf-8")
        response_data = {}

        def start_response(status, headers):
            response_data["status"] = status
            response_data["headers"] = headers

        with patch.dict(os.environ, {}, clear=True):
            result = application(
                {
                    "REQUEST_METHOD": "POST",
                    "PATH_INFO": "/api/chat",
                    "CONTENT_LENGTH": str(len(body)),
                    "wsgi.input": io.BytesIO(body),
                },
                start_response,
            )

        self.assertEqual(response_data["status"], "503 Service Unavailable")
        self.assertIn(b"GEMINI_API_KEY", result[0])


if __name__ == "__main__":
    unittest.main()
