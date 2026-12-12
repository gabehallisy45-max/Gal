from dataclasses import replace
import unittest

import chess
import chess.engine

from ace.candidates import Candidate, CandidateCollector
from ace.config import Settings
from ace.personality import Features, PositionFeatures
from ace.sacrifice import Sacrifice
from ace.selection import Verification, select

from ace.uci import parse_position


CP = chess.engine.Cp
MATE = chess.engine.Mate
OPERA = "e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 Nxb5 cxb5 Bxb5+ Nbd7 O-O-O Rd8 Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7"
BYRNE = "Nf3 Nf6 c4 g6 Nc3 Bg7 d4 O-O Bf4 d5 Qb3 dxc4 Qxc4 c6 e4 Nbd7 Rd1 Nb6 Qc5 Bg4 Bg5 Na4 Qa3 Nxc3 bxc3 Nxe4 Bxe7 Qb6 Bc4 Nxc3 Bc5 Rfe8+ Kf1"


def position(moves):
    board = chess.Board()
    for san in moves.split():
        board.push_san(san)
    return board


def line(board, san, score, rank=1, depth=17):
    copy = board.copy()
    return Candidate(board.parse_san(san.split()[0]), score,
                     tuple(copy.push_san(move) for move in san.split()), depth, rank)


class ChessTests(unittest.TestCase):
    def test_castling_en_passant_and_all_promotions(self):
        castle = parse_position("fen r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1 moves e1g1 e8c8".split())
        self.assertEqual(castle.king(chess.BLACK), chess.C8)
        self.assertEqual(castle.piece_at(chess.F1).piece_type, chess.ROOK)
        ep = parse_position("startpos moves e2e4 a7a6 e4e5 d7d5 e5d6".split())
        self.assertIsNone(ep.piece_at(chess.D5))
        self.assertEqual(ep.piece_at(chess.D6).piece_type, chess.PAWN)
        for letter, piece in zip("qrbn", (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)):
            promoted = parse_position(f"fen 7k/P7/8/8/8/8/8/7K w - - 0 1 moves a7a8{letter}".split())
            self.assertEqual(promoted.piece_at(chess.A8).piece_type, piece)

    def test_history_repetition_and_illegal_input(self):
        moves = "g1f3 g8f6 f3g1 f6g8"
        board = parse_position(f"startpos moves {moves} {moves}".split())
        self.assertEqual(len(board.move_stack), 8)
        self.assertTrue(board.is_repetition(3))
        for tokens in ("startpos moves e2e5", "startpos moves 0000", "fen junk"):
            with self.subTest(tokens=tokens), self.assertRaises(ValueError):
                parse_position(tokens.split())

    def test_score_perspective_and_comparable_depth(self):
        for board in (chess.Board(), position("e4")):
            a, b = list(board.legal_moves)[:2]
            collector = CandidateCollector(board, (a, b), 2)
            for rank, move, value in ((1, a, 42), (2, b, 34)):
                collector.record({"score": chess.engine.PovScore(CP(value), chess.WHITE),
                                  "pv": [move], "depth": 10, "multipv": rank})
            result = collector.finish(a)
            expected = 42 if board.turn else -42
            self.assertEqual(result.best.score.score(), expected)
            self.assertTrue(result.comparable)
            collector.record({"score": chess.engine.PovScore(CP(expected), board.turn),
                              "pv": [b], "depth": 11, "multipv": 1})
            self.assertFalse(collector.finish(b).comparable)

    def test_underpromotion_can_have_a_purpose(self):
        board = chess.Board("8/k1P5/2K5/8/8/8/8/8 w - - 0 1")
        candidate = line(board, "c8=R", CP(300))
        self.assertGreater(PositionFeatures(board).measure(candidate).creativity, 0.5)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.board = chess.Board()
        self.context = PositionFeatures(self.board)
        self.best = line(self.board, "e4", CP(60))
        self.attack = line(self.board, "d4", CP(51), 2)
        self.aggressive = Features(pressure=0.85, initiative=0.72, tactical=0.65, creativity=0.8)

    def decision(self, *candidates, profile="Tal", features=None, verification=None):
        measured = {self.attack.move: self.aggressive} if features is None else features
        return select(self.board, candidates or (self.best, self.attack), Settings(profile=profile),
                      self.context, measured, verification)

    def test_near_equal_and_deterministic(self):
        choice = self.decision()
        self.assertEqual(choice.move, self.attack.move)
        self.assertEqual(choice, self.decision(self.attack, self.best))
        self.assertEqual(choice, self.decision())

    def test_profiles_and_excessive_loss(self):
        best = replace(self.best, score=CP(140))
        for loss, expected in ((34, ("Competitive",)), (52, ("Competitive", "Tal")),
                               (100, ("Competitive", "Tal", "Extreme"))):
            attack = replace(self.attack, score=CP(140 - loss))
            for profile in ("Competitive", "Tal", "Extreme"):
                with self.subTest(loss=loss, profile=profile):
                    actual = self.decision(best, attack, profile=profile)
                    self.assertEqual(actual.move, best.move if profile in expected else attack.move)

    def test_mate_safety_and_objective_resistance(self):
        for best_score, alternative in ((MATE(4), CP(700)), (MATE(4), MATE(5)),
                                        (CP(-500), MATE(-16)), (MATE(-7), MATE(-4)),
                                        (CP(-220), CP(-231))):
            with self.subTest(best_score=best_score, alternative=alternative):
                self.assertEqual(self.decision(replace(self.best, score=best_score),
                                               replace(self.attack, score=alternative)).move,
                                 self.best.move)

    def test_quiet_safety_and_multipv_verification_veto(self):
        for scores in ((CP(152), CP(101)), (CP(87), CP(42)), (CP(-40), CP(-60))):
            with self.subTest(scores=scores):
                self.assertEqual(self.decision(replace(self.best, score=scores[0]),
                                               replace(self.attack, score=scores[1]),
                                               profile="Extreme").move, self.best.move)
        verification = {self.attack.move: Verification("completed", CP(-125))}
        self.assertEqual(self.decision(verification=verification).move, self.best.move)

    def test_new_primary_information_preserves_the_full_tolerance(self):
        best = replace(self.best, score=CP(148))
        attack = replace(self.attack, score=CP(108))
        latest = replace(best, score=CP(159), depth=best.depth + 1)
        decision = select(self.board, (best, attack), Settings(), self.context,
                          {attack.move: self.aggressive}, latest=(latest,))
        self.assertEqual(decision.move, best.move)
        self.assertEqual(decision.candidate.score, CP(159))
        self.assertIn("45 cp", decision.evaluations[1].rejection)

    def test_defensive_move_over_sacrifice(self):
        board = chess.Board("4k3/8/8/8/8/8/4r3/3QK3 w - - 0 1")
        self.assertTrue(board.is_check())
        context = PositionFeatures(board)
        best = line(board, "Qxe2+", CP(30))
        concession = next(move for move in board.legal_moves if move != best.move)
        alternative = Candidate(concession, CP(20), (concession,), 16, 2)
        measured = {concession: replace(self.aggressive,
                                        sacrifice=Sacrifice("Queen sacrifice", 780, 0.8))}
        decision = select(board, (best, alternative), Settings(), context, measured)
        self.assertEqual(decision.move, best.move)
        self.assertIn("defense", decision.evaluations[1].rejection)

    def test_unsound_sacrifice_does_not_get_bonus(self):
        unsound = replace(self.aggressive, sacrifice=Sacrifice("Knight sacrifice", 320, 0.06))
        decision = self.decision(features={self.attack.move: unsound})
        self.assertEqual(decision.move, self.best.move)
        self.assertIn("compensation", decision.evaluations[1].rejection)

    def test_real_queen_sacrifice_patterns_with_mocked_evaluations(self):
        board = position(OPERA)
        opera = line(board, "Qb8+ Nxb8 Rd8#", MATE(2))
        context = PositionFeatures(board)
        actual = context.measure(opera).sacrifice
        self.assertEqual(actual.kind, "Queen sacrifice")
        self.assertIn("forced mate in objective analysis", actual.reasons)

        board = position(BYRNE)
        attack = line(board, "Be6 Bxb6 Bxc4+ Kg1 Ne2+ Kf1 Nxd4+ Kg1 Ne2+ Kf1 Nc3+ Kg1 axb6",
                      CP(195), 2)
        context = PositionFeatures(board)
        features = context.measure(attack)
        self.assertEqual(features.sacrifice.kind, "Queen sacrifice")
        best = line(board, "Nb5", CP(210))
        decision = select(board, (best, attack), Settings(), context, {attack.move: features},
                          {attack.move: Verification("completed", CP(194))})
        self.assertEqual(decision.move, attack.move)
        decision = select(board, (best, attack), Settings(), context, {attack.move: features},
                          {attack.move: Verification("completed", CP(115))})
        self.assertEqual(decision.move, best.move)

    def test_meaningless_check_is_not_treated_as_a_major_attack(self):
        # A rook check against a king with open escape squares.
        board = chess.Board("4k3/8/8/8/8/8/8/R6K w - - 0 1")
        candidate = line(board, "Ra8+ Kf7", CP(20))
        context = PositionFeatures(board)
        actual = context.measure(candidate)
        self.assertLess(actual.initiative, 0.4)
        self.assertLess(actual.tactical, 0.5)

    def test_ordinary_exchange_is_not_a_sacrifice(self):
        board = position("e4 e5 Nf3 Nc6 Bb5 a6")
        candidate = line(board, "Bxc6 dxc6 O-O", CP(20))
        self.assertEqual(PositionFeatures(board).measure(candidate).sacrifice.kind, "None")
