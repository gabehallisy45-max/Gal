from pathlib import Path
from queue import Empty, Queue
import os
import subprocess
import sys
from threading import Thread
import time
import unittest

import chess
import chess.engine

from ace.backend import SearchControl, Stockfish
from ace.budget import Budget, from_go
from ace.config import Settings, find_stockfish
from ace.search import choose

from test_decisions import OPERA, position


PROJECT = Path(__file__).resolve().parents[1]
CRASH = Path(__file__).with_name("crashing_backend.py")


def stockfish_path():
    try:
        return find_stockfish("<auto>")
    except FileNotFoundError:
        return None


class Client:
    def __init__(self, path):
        env = os.environ.copy()
        env["STOCKFISH_PATH"] = path
        self.process = subprocess.Popen([sys.executable, "-u", str(PROJECT / "engine.py")],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, env=env, cwd=PROJECT)
        self.lines = Queue()
        self.stderr = []
        self.read_out = Thread(target=self._read_output, daemon=True)
        self.read_err = Thread(target=self._read_errors, daemon=True)
        self.read_out.start()
        self.read_err.start()

    def _read_output(self):
        for line in self.process.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)

    def _read_errors(self):
        self.stderr.extend(self.process.stderr.readlines())

    def write(self, *lines):
        self.process.stdin.write("\n".join(lines) + "\n")
        self.process.stdin.flush()

    def until(self, prefix, timeout=6):
        cutoff = time.monotonic() + timeout
        lines = []
        while True:
            try:
                line = self.lines.get(timeout=max(0, cutoff - time.monotonic()))
            except Empty as exc:
                raise AssertionError(f"timed out waiting for {prefix}; received {lines}") from exc
            if line is None:
                raise AssertionError(f"engine exited before {prefix}; received {lines}")
            assert line.startswith(("id ", "option ", "uciok", "readyok", "info ", "bestmove ")), line
            lines.append(line)
            if line.startswith(prefix):
                return lines

    def close(self):
        try:
            if self.process.poll() is None:
                self.write("quit")
            self.process.wait(timeout=5)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            self.read_out.join(timeout=1)
            self.read_err.join(timeout=1)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process.stderr.close()
        assert self.process.returncode == 0, self.stderr


class ProtocolWithoutStockfish(unittest.TestCase):
    def setUp(self):
        self.client = Client(str(PROJECT / "missing stockfish"))
        self.addCleanup(self.client.close)

    def test_initialization_options_and_invalid_backend(self):
        self.client.write("uci")
        options = self.client.until("uciok")
        self.assertTrue(any("Profile type combo default Tal" in line for line in options))
        self.assertTrue(any("Queen Sacrifice Preference" in line for line in options))
        self.client.write("setoption name Candidate Count value 0", "setoption name Debug value true",
                          "setoption name Profile value Extreme", "isready")
        errors = self.client.until("readyok")
        self.assertTrue(any("Candidate Count must be" in line for line in errors))
        self.client.write("position startpos moves e2e4", "go depth 8")
        lines = self.client.until("bestmove")
        self.assertTrue(any("Stockfish executable not found" in line for line in lines))
        board = position("e4")
        self.assertIn(chess.Move.from_uci(lines[-1].split()[1]), board.legal_moves)
        self.client.write("uci")
        self.assertTrue(any("Profile type combo default Extreme" in line
                            for line in self.client.until("uciok")))

    def test_checkmate_stalemate_and_single_move(self):
        for fen, expected in (
            ("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "0000"),
            ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "0000"),
            ("7k/8/5QK1/8/8/8/8/8 b - - 0 1", "h8g8"),
        ):
            with self.subTest(fen=fen):
                self.client.write(f"position fen {fen}", "go depth 8")
                self.assertEqual(self.client.until("bestmove")[-1], f"bestmove {expected}")

    def test_automatic_draw_can_still_have_legal_moves(self):
        board = chess.Board("7k/8/8/8/8/8/8/7K w - - 0 1")
        self.assertTrue(board.is_insufficient_material())
        self.client.write(f"position fen {board.fen()}", "go depth 8")
        move = self.client.until("bestmove")[-1].split()[1]
        self.assertIn(chess.Move.from_uci(move), board.legal_moves)

    def test_searchmoves_restricts_fallback_and_load_errors_are_clean(self):
        self.client.write("position startpos", "position startpos moves h2h8",
                          "go nodes 50 searchmoves b1c3")
        lines = self.client.until("bestmove")
        self.assertTrue(lines[0].startswith("info string position:"))
        self.assertEqual(lines[-1], "bestmove b1c3")

    def test_backend_crash_keeps_reported_legal_leader(self):
        backend = Stockfish()
        self.addCleanup(backend.close)
        backend.engine = chess.engine.SimpleEngine.popen_uci([sys.executable, str(CRASH)])
        backend.path = str(Path(sys.executable).resolve())
        errors = []
        board = chess.Board()
        decision = choose(backend, board, Settings(stockfish_path=sys.executable),
                          Budget(depth=7), SearchControl(), object(), error=errors.append)
        self.assertEqual(decision.move.uci(), "e2e4")
        self.assertIn("backend:", errors[0])

    def test_budget_parses_clock_and_accounts_for_previous_nodes(self):
        budget, moves = from_go("wtime 10000 btime 8000 winc 200 movestogo 20 nodes 30000 "
                                "searchmoves e2e4 d2d4".split(), chess.Board(), 1)
        self.assertEqual(len(moves), 2)
        self.assertAlmostEqual(budget.seconds, 0.65)
        budget.started -= 0.47
        budget.used_nodes = 20500
        self.assertTrue(budget.can_pause_primary(budget.used_nodes))
        second = budget.limit(verification=True, slices=2)
        self.assertLessEqual(budget.used_nodes + second.nodes * 2, 30000)


@unittest.skipUnless(stockfish_path(), "set STOCKFISH_PATH to run live UCI tests")
class LiveUCI(unittest.TestCase):
    def setUp(self):
        self.client = Client(stockfish_path())
        self.addCleanup(self.client.close)
        self.client.write("uci", "isready")
        self.client.until("readyok")

    def test_depth_nodes_movetime_clocks_repeated_and_clean(self):
        board = position("e4 e5 Nf3 Nc6")
        history = " ".join(move.uci() for move in board.move_stack)
        self.client.write("setoption name Hash value 16", "setoption name Threads value 1",
                          "setoption name Debug value true", "ucinewgame",
                          f"position startpos moves {history}")
        for go in ("go depth 8", "go nodes 18000", "go movetime 200",
                   "go wtime 5000 btime 5000 winc 100 binc 100 movestogo 12"):
            with self.subTest(go=go):
                self.client.write(go)
                result = self.client.until("bestmove")
                self.assertIn(chess.Move.from_uci(result[-1].split()[1]), board.legal_moves)
                self.assertTrue(any(line.startswith("info depth") for line in result), result)
                self.assertTrue(any("selected" in line for line in result), result)
                self.assertFalse(any("backend:" in line or "search failed" in line for line in result))

    def test_infinite_stop_responsive_and_subsequent_search(self):
        self.client.write("position startpos", "go infinite", "isready")
        self.assertEqual(self.client.until("readyok", timeout=1)[-1], "readyok")
        with self.assertRaises(Empty):
            self.client.lines.get(timeout=0.14)
        self.client.write("stop")
        lines = self.client.until("bestmove", timeout=2)
        self.assertIn(chess.Move.from_uci(lines[-1].split()[1]), chess.Board().legal_moves)
        self.client.write("position startpos moves e2e4", "go depth 6")
        lines = self.client.until("bestmove")
        self.assertIn(chess.Move.from_uci(lines[-1].split()[1]), position("e4").legal_moves)

    def test_stockfish_and_wrapper_preserve_morphy_mate(self):
        board = position(OPERA)
        self.client.write(f"position fen {board.fen()}", "go depth 12")
        result = self.client.until("bestmove")
        move = chess.Move.from_uci(result[-1].split()[1])
        self.assertIn(move, board.legal_moves)
        self.assertEqual(board.san(move), "Qb8+")
        self.assertTrue(any("score mate 2" in line for line in result))
