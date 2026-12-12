import time
import unittest

import chess
import chess.engine
from fastapi.testclient import TestClient

from ace.candidates import Candidate
from ace.config import find_stockfish
from gal_web.review import classify
from gal_web.server import create_app
from gal_web.settings import Limits


class Grades(unittest.TestCase):
    def test_centipawn_and_mate_grades(self):
        board = chess.Board()
        e4 = chess.Move.from_uci("e2e4")
        f3 = chess.Move.from_uci("f2f3")
        top = Candidate(e4, chess.engine.Cp(30), (e4,), 12)
        candidate = Candidate(f3, chess.engine.Cp(-220), (f3,), 12)
        self.assertEqual(classify(board, top, top, None)[0], "top")
        self.assertEqual(classify(board, top, top, None, "King's Pawn Game")[0], "theory")
        self.assertEqual(classify(board, top, candidate, None)[0], "horrible")
        self.assertEqual(classify(board, top, None, None)[0], "unrated")
        mate = Candidate(e4, chess.engine.Mate(3), (e4,), 12)
        draw = Candidate(f3, chess.engine.Cp(0), (f3,), 12)
        self.assertEqual(classify(board, mate, draw, None)[0], "overlooked")

    def test_forced_label_requires_one_legal_move(self):
        # Use the exact position after the queen offer from the Opera Game.
        board = chess.Board("4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16")
        board.push_uci("b3b8")
        self.assertEqual(board.legal_moves.count(), 1)
        self.assertEqual(classify(board, None, None, None)[0], "only")


class ReviewAPI(unittest.TestCase):
    def test_pgn_import_preserves_result_and_move_numbers(self):
        with TestClient(create_app(Limits(stockfish="/unavailable-engine"))) as client:
            client.get("/api/config")
            response = client.post("/api/positions", json={"pgn":
                '[Event "Example"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 1-0'})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn('[Result "1-0"]', response.json()["pgn"])
            self.assertIn('1. e4 e5 2. Nf3 1-0', response.json()["pgn"])

    def test_review_calls_real_engine_and_keeps_sessions_separate(self):
        try:
            stockfish = find_stockfish("<auto>")
        except FileNotFoundError:
            self.skipTest("Set STOCKFISH_PATH to test with a real engine.")
        fen = "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"
        with TestClient(create_app(Limits(stockfish=stockfish))) as client:
            client.get("/api/config")
            invalid = client.post("/api/reviews", json={"fen": fen, "moves": ["b3b1", "e8e1"]})
            self.assertEqual(invalid.status_code, 422)
            original_cookie = client.cookies.get("gal_session")
            moves = ["b3b8", "d7b8", "d1d8"]
            response = client.post("/api/reviews", json={"fen": fen, "moves": moves})
            self.assertEqual(response.status_code, 202, response.text)
            review = response.json()
            self.assertIn("16. Qb8+ Nxb8 17. Rd8# 1-0", review["position"]["pgn"])
            client.cookies.clear()
            client.get("/api/config")
            self.assertEqual(client.get(f"/api/reviews/{review['id']}").status_code, 404)
            client.cookies.set("gal_session", original_cookie)
            self.assertEqual(client.get("/api/reviews/current").json()["id"], review["id"])
            for _ in range(70):
                result = client.get(f"/api/reviews/{review['id']}").json()
                if result["state"] != "running":
                    break
                time.sleep(.05)
            self.assertEqual(result["state"], "complete", result)
            self.assertEqual(len(result["moves"]), 3)
            self.assertEqual(result["moves"][1]["label"], "Only Move")
            self.assertEqual(result["moves"][2]["label"], "Top")
            self.assertEqual(result["moves"][0]["best"]["score"]["mate"], 2)
