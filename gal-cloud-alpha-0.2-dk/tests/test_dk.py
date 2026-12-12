import unittest
from unittest.mock import Mock, patch

import chess
import chess.engine

from ace.backend import SearchControl
from ace.budget import Budget
from ace.candidates import Analysis, Candidate
from ace.config import Settings, PROFILES
from ace.dk import queen_blunders, choose_dk
from ace.search import choose
from gal_web.settings import Preferences


class DKTests(unittest.TestCase):
    def test_opening_uses_objective_line(self):
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        line = Candidate(move, chess.engine.Cp(30), (move,), 8)
        backend = Mock()
        backend.analyse.return_value = Analysis((line,), line, move, 2000, True)
        result = choose(backend, board, Settings(profile="DK"),
                        Budget(depth=8), SearchControl(), object())
        self.assertEqual(result.move, move)
        self.assertEqual(backend.analyse.call_args.args[2], 1)

    def test_random_queen_offer_both_colors(self):
        board = chess.Board("4k3/8/8/8/3p4/8/3Q4/4K3 w - - 0 1")
        for position in (board, board.mirror()):
            legal = list(position.legal_moves)
            offers = queen_blunders(position, legal)
            self.assertTrue(offers)
            normal = next(m for m in legal if m not in offers)
            line = Candidate(normal, chess.engine.Cp(200), (normal,), 8)
            analysis = Analysis((line,), line, normal)
            with patch("ace.dk.random.random", return_value=0):
                decision = choose_dk(analysis, position, legal, 100)
                self.assertIn(decision.move, offers)
                self.assertIsNone(decision.candidate)
            with patch("ace.dk.random.random", return_value=0.99):
                self.assertEqual(choose_dk(analysis, position, legal, 100).move, normal)

    def test_no_queen_no_blunders(self):
        board = chess.Board("4k3/8/8/8/8/8/3R4/4K3 w - - 0 1")
        self.assertEqual(queen_blunders(board, list(board.legal_moves)), [])

    def test_tal_has_strongest_attack_weights(self):
        tal = PROFILES["Tal"]
        for name in ("Competitive", "Extreme"):
            other = PROFILES[name]
            for key in ("aggression", "creativity", "sacrifice", "queen"):
                self.assertGreater(getattr(tal, key), getattr(other, key))
        self.assertLess(tal.loss, PROFILES["Extreme"].loss)

    def test_web_accepts_profile(self):
        self.assertEqual(Preferences(profile="DK").profile, "DK")
