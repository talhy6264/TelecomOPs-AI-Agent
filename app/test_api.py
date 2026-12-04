import unittest
import urllib.error
from unittest.mock import patch

from fastapi import HTTPException

from app.main import ChatRequest, chat, generate_response
from integration.ollama_client import MODEL_NAME


class TestChatApi(unittest.TestCase):

    @patch("app.main.request_json")
    def test_generate_response_uses_configured_model(self, request_json):
        request_json.return_value = {"response": "  Check site power.  "}

        answer = generate_response("Why is a cell site offline?")

        self.assertEqual(answer, "Check site power.")
        payload = request_json.call_args.kwargs["payload"]
        self.assertEqual(payload["model"], MODEL_NAME)
        self.assertFalse(payload["stream"])

    @patch("app.main.request_json")
    def test_chat_surfaces_ollama_connection_errors(self, request_json):
        request_json.side_effect = urllib.error.URLError("unavailable")

        with self.assertRaises(HTTPException) as error:
            chat(ChatRequest(message="Suggest a diagnostic check."))

        self.assertEqual(error.exception.status_code, 502)
