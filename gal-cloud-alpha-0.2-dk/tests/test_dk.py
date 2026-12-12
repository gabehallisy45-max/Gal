import unittest
from unittest.mock import Mock

import chess
import chess.engine

from ace.backend import SearchControl
from ace.budget import Budget
from ace.candidates import Analysis, Candidate
from ace.config import Settings
from ace.dk import choose_worst
from ace.search import choose
from gal_web.settings import Preferences


class DKTests(unittest.TestCase):
    def setUp(self):
        self.board = chess.Board()
        self.moves = list(self.board.legal_moves)

    def lines(self, scores):
        return tuple(Candidate(m, s, (m,), 6, i + 1)
                     for i, (m, s) in enumerate(zip(self.moves, scores)))

    def test_all_moves_beyond_normal_candidate_cap(self):
        scores = [chess.engine.Cp(i) for i in range(20)]
        scores[-1] = chess.engine.Cp(-900)
        lines = self.lines(scores)
        backend = Mock()
        backend.analyse.return_value = Analysis(lines, lines[0], lines[0].move, 2000, True)
        decision = choose(backend, self.board, Settings(profile='DK', candidates=1),
                          Budget(depth=6), SearchControl(), object())
        self.assertEqual(decision.move, self.moves[-1])
        self.assertEqual(len(decision.evaluations), 20)
        self.assertEqual(backend.analyse.call_args.args[2], 20)
        self.assertEqual(set(backend.analyse.call_args.kwargs['root_moves']), set(self.moves))

    def test_shortest_losing_mate_preferred(self):
        lines = self.lines([chess.engine.Mate(-5), chess.engine.Mate(-1)] + [chess.engine.Cp(-999)] * 18)
        self.assertEqual(choose_worst(Analysis(lines), self.moves, 0).move, self.moves[1])

    def test_black_uses_root_side_score(self):
        self.board.push_san('e4')
        self.moves = list(self.board.legal_moves)
        white_scores = [chess.engine.PovScore(chess.engine.Cp(i), chess.WHITE) for i in range(len(self.moves))]
        lines = self.lines([s.pov(self.board.turn) for s in white_scores])
        self.assertEqual(choose_worst(Analysis(lines), self.moves, 0).move, self.moves[-1])

    def test_incomplete_scan_is_not_verified(self):
        lines = self.lines([chess.engine.Cp(0)] * 19)
        decision = choose_worst(Analysis(lines), self.moves, 0)
        self.assertIsNone(decision.candidate)
        self.assertTrue(decision.reason.startswith('DK incomplete:'))

    def test_tie_is_deterministic(self):
        lines = self.lines([chess.engine.Cp(0)] * 20)
        self.assertEqual(choose_worst(Analysis(lines[::-1]), self.moves, 0).move,
                         min(self.moves, key=lambda m: m.uci()))

    def test_web_accepts_profile(self):
        self.assertEqual(Preferences(profile='DK').profile, 'DK')
