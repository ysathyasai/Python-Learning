from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from flask import Flask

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

    def test_quick_start_page_and_math_example(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Local rule-based demo", page.data)
        example = self.client.post("/chat", json={"message": "What is 3 + 4?"})
        self.assertEqual(example.status_code, 200)
        self.assertRegex(example.json["reply"], r"(?<!\d)7(?!\d)")

    def test_explicit_echo_preserves_casing_and_takes_precedence(self):
        for message, expected in (
            ("Repeat after me Hello, NASA!", "Hello, NASA!"),
            ("SAY Python & Tea", "Python & Tea"),
            ("outside people say this in conversation", None),
        ):
            with self.subTest(message=message):
                result = self.client.post("/chat", json={"message": message})
                self.assertEqual(result.status_code, 200)
                if expected is None:
                    self.assertFalse(result.json["reply"].startswith("You asked me to say:"))
                else:
                    self.assertEqual(result.json["reply"], f"You asked me to say: {expected}")

    def test_arithmetic_requires_one_complete_two_operand_expression(self):
        valid = {
            "calculate 7*8": "The answer is 56.",
            "Calculate -3.5 × 2!": "The answer is -7.",
            "What is 2 + 4?": "The answer is 6.",
            "What is 1 / 0?": "I can't divide by zero.",
            "calculate 2 + 3 * 4": "Try one operation, for example: Calculate 3 + 4.",
            "What is 2 + 3 * 4?": "Try one operation, for example: Calculate 3 + 4.",
        }
        for message, expected in valid.items():
            with self.subTest(message=message):
                result = self.client.post("/chat", json={"message": message})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json, {"reply": expected})


class DirectLaunchTests(unittest.TestCase):
    def test_direct_launch_is_loopback_and_debug_off(self):
        with patch.object(Flask, "run", autospec=True) as run:
            namespace = runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
        run.assert_called_once_with(namespace["app"], host="127.0.0.1", port=5000, debug=False)
