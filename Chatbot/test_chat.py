import unittest
from unittest.mock import patch

from app import app


class ChatInputTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_blank_or_missing_message_gets_json_feedback(self):
        for payload in ({}, {"message": ""}, {"message": " \t\n "}):
            with self.subTest(payload=payload), patch("app.get_bot_response", return_value="Fixture reply") as reply:
                response = self.client.post("/chat", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json, {"error": "Please enter a message."})
                reply.assert_not_called()

    def test_valid_message_is_trimmed_and_keeps_reply_shape(self):
        with patch("app.get_bot_response", return_value="Fixture reply") as reply:
            response = self.client.post("/chat", json={"message": "  hello  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"reply": "Fixture reply"})
        reply.assert_called_once_with("hello")

    def test_normal_greeting_reaches_the_rule_engine(self):
        response = self.client.post("/chat", json={"message": "hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json), {"reply"})
        self.assertIsInstance(response.json["reply"], str)
        self.assertTrue(response.json["reply"].strip())
