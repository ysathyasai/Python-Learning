from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from flask import Flask

from app import app


class OpeningMoveTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def choose(self, symbol):
        response = self.client.post("/set-symbol", json={"symbol": symbol})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["success"])

    def test_ai_cannot_open_when_human_is_x(self):
        self.choose("X")
        denied = self.client.post("/make-move", json={})
        self.assertEqual(denied.status_code, 409)
        self.assertIn("error", denied.json)
        human_move = self.client.post("/make-move", json={"position": 0})
        self.assertEqual(human_move.status_code, 200)
        self.assertEqual(human_move.json["board"][0], "X")
        self.assertEqual(human_move.json["board"].count("O"), 1)

    def test_ai_opens_once_when_human_is_o(self):
        self.choose("O")
        opened = self.client.post("/make-move", json={})
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(opened.json["board"].count("X"), 1)
        self.assertEqual(opened.json["board"].count("O"), 0)
        self.assertEqual(opened.json["currentPlayer"], "O")

        denied = self.client.post("/make-move", json={})
        self.assertEqual(denied.status_code, 409)
        self.assertIn("error", denied.json)
        available = opened.json["board"].index("")
        continued = self.client.post("/make-move", json={"position": available})
        self.assertEqual(continued.status_code, 200)
        self.assertEqual(continued.json["board"][available], "O")
        self.assertEqual(continued.json["board"].count("X"), 2)

    def test_new_game_can_open_again(self):
        for _ in range(2):
            self.choose("O")
            opened = self.client.post("/make-move", json={})
            self.assertEqual(opened.status_code, 200)
            self.assertEqual(opened.json["board"].count("X"), 1)
            self.assertEqual(opened.json["board"].count("O"), 0)


class BrowserGameTests(unittest.TestCase):
    def test_two_browsers_keep_their_own_marks_and_board(self):
        first = app.test_client()
        second = app.test_client()

        self.assertEqual(first.post("/set-symbol", json={"symbol": "X"}).status_code, 200)
        opening = first.post("/make-move", json={"position": 0}).json
        self.assertEqual(opening["board"][0], "X")

        self.assertEqual(second.post("/set-symbol", json={"symbol": "O"}).status_code, 200)
        other = second.post("/make-move", json={}).json
        self.assertEqual(other["board"].count("X"), 1)

        free_first = opening["board"].index("")
        continue_first = first.post("/make-move", json={"position": free_first})
        self.assertEqual(continue_first.status_code, 200)
        self.assertEqual(continue_first.json["board"][0], "X")
        self.assertEqual(continue_first.json["board"][free_first], "X")
        self.assertEqual(continue_first.json["currentPlayer"], "X")

        self.assertEqual(first.post("/set-symbol", json={"symbol": "X"}).status_code, 200)
        free_other = other["board"].index("")
        continue_other = second.post("/make-move", json={"position": free_other})
        self.assertEqual(continue_other.status_code, 200)
        self.assertEqual(continue_other.json["board"][free_other], "O")
        self.assertEqual(continue_other.json["board"].count("X"), 2)
        self.assertEqual(continue_other.json["currentPlayer"], "O")


class FinishedGameTests(unittest.TestCase):
    def test_finished_game_keeps_its_board_and_result(self):
        for moves, winner in (([0, 1, 3], "O"), ([0, 1, 6, 5, 8], "tie")):
            with self.subTest(winner=winner):
                client = app.test_client()
                self.assertEqual(client.post("/set-symbol", json={"symbol": "X"}).status_code, 200)
                for position in moves:
                    ended = client.post("/make-move", json={"position": position})
                    self.assertEqual(ended.status_code, 200)
                final = ended.json
                self.assertTrue(final["gameOver"])
                self.assertEqual(final["winner"], winner)
                self.assertIsNone(final["currentPlayer"])
                click = final["board"].index("") if "" in final["board"] else 0
                for payload in ({"position": click}, {}):
                    stale = client.post("/make-move", json=payload)
                    self.assertEqual(stale.status_code, 200)
                    self.assertEqual(stale.json, final)
                    self.assertNotIn("Set-Cookie", stale.headers)
                self.assertEqual(client.post("/set-symbol", json={"symbol": "X"}).status_code, 200)
                new = client.post("/make-move", json={"position": 0}).json
                self.assertFalse(new["gameOver"])
                self.assertEqual(new["board"].count("X"), 1)


class DirectLaunchTests(unittest.TestCase):
    def test_direct_launch_is_loopback_and_debug_off(self):
        with patch.object(Flask, "run", autospec=True) as run:
            namespace = runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
        run.assert_called_once_with(namespace["app"], host="127.0.0.1", port=5000, debug=False)
