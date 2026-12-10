import unittest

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
