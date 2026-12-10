from functools import cache
import unittest

from app import check_winner, get_best_move


FULL = (1 << 9) - 1
WINS = (7, 56, 448, 73, 146, 292, 273, 84)


def outcome(x, o):
    if any(x & line == line for line in WINS):
        return "X"
    if any(o & line == line for line in WINS):
        return "O"
    return "tie" if x | o == FULL else None


def successors(x, o, x_turn):
    for square in range(9):
        bit = 1 << square
        if not ((x | o) & bit):
            yield (x | bit, o) if x_turn else (x, o | bit)


@cache
def optimal_value(x, o, x_turn):
    terminal = outcome(x, o)
    if terminal is not None:
        return {"X": 1, "O": -1, "tie": 0}[terminal]
    best = max if x_turn else min
    return best(optimal_value(a, b, not x_turn) for a, b in successors(x, o, x_turn))


def reachable():
    pending = [(0, 0, True)]
    seen = set()
    while pending:
        x, o, x_turn = pending.pop()
        if (x, o) in seen:
            continue
        seen.add((x, o))
        yield x, o, x_turn
        if outcome(x, o) is None:
            pending.extend((a, b, not x_turn) for a, b in successors(x, o, x_turn))


class SearchTests(unittest.TestCase):
    def test_search_accepts_an_explicit_symbol_and_an_immutable_board(self):
        board = ("X", "X", "", "O", "O", "", "", "", "")
        self.assertEqual(get_best_move(board, "X"), 2)
        o_board = ("X", "X", "O", "X", "O", "", "", "", "")
        self.assertEqual(get_best_move(o_board, "O"), 6)

    def test_every_reachable_position_matches_an_independent_oracle(self):
        total = 0
        turns = {"X": 0, "O": 0}
        for x, o, x_turn in reachable():
            total += 1
            board = ["X" if x & (1 << i) else "O" if o & (1 << i) else "" for i in range(9)]
            terminal = outcome(x, o)
            self.assertEqual(check_winner(board), terminal, (x, o))
            if terminal is not None:
                continue
            symbol = "X" if x_turn else "O"
            turns[symbol] += 1
            original = board.copy()
            move = get_best_move(board, symbol)
            self.assertEqual(board, original, (x, o))
            self.assertIn(move, [i for i, mark in enumerate(board) if not mark], (x, o))
            bit = 1 << move
            after = (x | bit, o) if x_turn else (x, o | bit)
            self.assertEqual(optimal_value(*after, not x_turn), optimal_value(x, o, x_turn), (x, o))
        self.assertEqual(total, 5478)
        self.assertEqual(turns, {"X": 2423, "O": 2097})
