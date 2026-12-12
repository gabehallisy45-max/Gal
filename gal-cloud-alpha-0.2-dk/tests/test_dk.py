import unittest
from unittest.mock import Mock, patch

import chess
import chess.engine

from ace.backend import SearchControl
from ace.budget import Budget
from ace.candidates import Analysis, Candidate
from ace.config import Settings, PROFILES
from ace.dk import queen_blunders, choose_dk, bad_move
from ace.search import choose
from gal_web.review import classify
from gal_web.settings import Preferences


def line(move, cp, rank=1):
    return Candidate(move, chess.engine.Cp(cp), (move,), 10, rank)


class DKTests(unittest.TestCase):
    def test_opening_scans_all_legal_and_avoids_good_moves(self):
        board = chess.Board()
        legal = list(board.legal_moves)
        good = chess.Move.from_uci("e2e4")
        bad = chess.Move.from_uci("f2f3")
        lines = (line(good, 40), line(bad, -220, 2))
        backend = Mock()
        backend.analyse.return_value = Analysis(lines, lines[0], good, 2000, True)
        result = choose(backend, board, Settings(profile="DK"),
                        Budget(depth=10), SearchControl(), object())
        self.assertEqual(result.move, bad)
        self.assertEqual(backend.analyse.call_args.args[2], len(legal))
        self.assertEqual(set(backend.analyse.call_args.kwargs["root_moves"]), set(legal))
        self.assertIn(classify(board, lines[0], lines[1], None)[0],
                      ("imprecise", "error", "overlooked", "horrible"))

    def test_queen_preference_only_for_bad_moves_both_colors(self):
        board = chess.Board("4k3/8/8/8/3p4/8/3Q4/4K3 w - - 0 1")
        for position in (board, board.mirror()):
            legal = list(position.legal_moves)
            offers = queen_blunders(position, legal)
            self.assertTrue(offers)
            normal = next(m for m in legal if m not in offers)
            queen = line(offers[0], -500, 2)
            other = line(next(m for m in legal if m not in offers and m != normal), -900, 3)
            best = line(normal, 200)
            analysis = Analysis((best, queen, other), best, normal)
            with patch("ace.dk.random.random", return_value=0):
                self.assertEqual(choose_dk(analysis, position, legal, 100).move, queen.move)
            with patch("ace.dk.random.random", return_value=.99):
                self.assertEqual(choose_dk(analysis, position, legal, 100).move, other.move)
            good_queen = line(offers[0], 190, 2)
            with patch("ace.dk.random.random", return_value=0):
                self.assertEqual(choose_dk(Analysis((best, good_queen, other), best, normal),
                                           position, legal, 100).move, other.move)

    def test_equivalent_moves_are_not_called_bad(self):
        board = chess.Board()
        legal = list(board.legal_moves)
        best, near = line(legal[0], 30), line(legal[1], 20, 2)
        self.assertFalse(bad_move(board, best, near))
        decision = choose_dk(Analysis((best, near), best, best.move), board, legal, 0)
        self.assertEqual(decision.move, near.move)
        self.assertIn("no negative grade established", decision.reason)

    def test_incomplete_search_does_not_choose_known_best(self):
        board = chess.Board()
        legal = list(board.legal_moves)
        best = line(legal[0], 30)
        decision = choose_dk(Analysis((), best, best.move), board, legal, 0)
        self.assertNotEqual(decision.move, best.move)
        self.assertIn("unverified", decision.reason)

    def test_mate_preserving_move_is_not_bad(self):
        board = chess.Board()
        moves = list(board.legal_moves)
        best = Candidate(moves[0], chess.engine.Mate(2), (moves[0],), 10)
        slower = Candidate(moves[1], chess.engine.Mate(5), (moves[1],), 10, 2)
        self.assertFalse(bad_move(board, best, slower))

    def test_tal_has_strongest_attack_weights(self):
        tal = PROFILES["Tal"]
        for name in ("Competitive", "Extreme"):
            other = PROFILES[name]
            for key in ("aggression", "creativity", "sacrifice", "queen"):
                self.assertGreater(getattr(tal, key), getattr(other, key))
        self.assertLess(tal.loss, PROFILES["Extreme"].loss)

    def test_web_accepts_profile(self):
        self.assertEqual(Preferences(profile="DK").profile, "DK")
