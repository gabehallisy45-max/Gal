from dataclasses import dataclass, replace
from pathlib import Path
import re
import sys
from threading import Lock, Thread
import time

import chess

from .backend import SearchControl, Stockfish
from .budget import from_go
from .config import Settings, load_settings, option_lines, set_option
from .diagnostics import info_lines
from .search import BACKEND_ERRORS, choose
from .selection import Decision


def parse_position(tokens):
    if not tokens:
        raise ValueError("position requires startpos or fen")
    if tokens[0] == "startpos":
        board = chess.Board()
        tail = tokens[1:]
    elif tokens[0] == "fen" and len(tokens) >= 7:
        board = chess.Board(" ".join(tokens[1:7]))
        if not board.is_valid():
            raise ValueError(f"illegal FEN (status {board.status()})")
        tail = tokens[7:]
    else:
        raise ValueError("position requires startpos or a six-field FEN")
    if tail:
        if tail[0] != "moves":
            raise ValueError("expected moves after position")
        for uci in tail[1:]:
            move = board.parse_uci(uci)
            if move == chess.Move.null():
                raise ValueError("null moves are not legal game history")
            board.push(move)
    return board


@dataclass
class Job:
    control: SearchControl
    thread: Thread | None = None


class Protocol:
    def __init__(self, settings, source=None, output=None):
        self.settings = settings
        self.source = sys.stdin if source is None else source
        self.output = sys.stdout if output is None else output
        self.board = chess.Board()
        self.game = object()
        self.backend = Stockfish()
        self.backend_lock = Lock()
        self.output_lock = Lock()
        self.job = None
        self.jobs = []

    def send(self, *lines):
        with self.output_lock:
            for line in lines:
                self._write(line)

    def _write(self, line):
        print(" ".join(line.splitlines()), file=self.output, flush=True)

    def stop(self):
        if self.job:
            self.job.control.cancel()

    def discard(self):
        with self.output_lock:
            job, self.job = self.job, None
        if job:
            job.control.cancel()

    def start(self, tokens):
        board = self.board.copy()
        settings, game = self.settings, self.game
        budget, root_moves = from_go(tokens, board, settings.threads)
        self.discard()
        job = Job(SearchControl())

        def work():
            errors = []
            last_info = budget.started

            def progress(candidate, nodes):
                nonlocal last_info
                now = time.monotonic()
                if now - last_info < 0.30 or job.control.stopped.is_set():
                    return
                last_info = now
                current = Decision(candidate.move, candidate, nodes=nodes)
                with self.output_lock:
                    if self.job is job:
                        for line in info_lines(board, current, round((now - budget.started) * 1000), False):
                            self._write(line)

            with self.backend_lock:
                if job.control.stopped.is_set() and self.job is not job:
                    return
                try:
                    decision = choose(self.backend, board, settings, budget, job.control, game,
                                      root_moves, errors.append, progress)
                except Exception as exc:
                    self.backend.close()
                    errors.append(f"search failed ({type(exc).__name__}): {exc}")
                    legal = sorted(board.legal_moves if root_moves is None else root_moves,
                                   key=lambda move: move.uci())
                    decision = Decision(legal[0] if legal else None, reason="legal fallback")
            if budget.infinite:
                job.control.stopped.wait()
            with self.output_lock:
                if self.job is not job:
                    return
                for error in errors:
                    self._write(f"info string {error}")
                elapsed = round((time.monotonic() - budget.started) * 1000)
                for line in info_lines(board, decision, elapsed, settings.debug):
                    self._write(line)
                self._write(f"bestmove {decision.move.uci() if decision.move else '0000'}")
                self.job = None

        self.job = job
        job.thread = Thread(target=work, daemon=True, name="uci-search")
        self.jobs = [previous for previous in self.jobs if previous.is_alive()]
        self.jobs.append(job.thread)
        job.thread.start()

    def run(self):
        try:
            for line in self.source:
                parts = line.strip().split(maxsplit=1)
                if not parts:
                    continue
                command = parts[0]
                args = parts[1] if len(parts) == 2 else ""
                try:
                    if command == "uci":
                        self.send("id name Gal - Alpha 0.2",
                                  "id author Gal contributors",
                                  *option_lines(self.settings), "uciok")
                    elif command == "isready":
                        if self.job is None and self.backend_lock.acquire(blocking=False):
                            try:
                                self.backend.ready(self.settings).ping()
                            except BACKEND_ERRORS:
                                self.backend.close()
                            finally:
                                self.backend_lock.release()
                        self.send("readyok")
                    elif command == "setoption":
                        match = re.fullmatch(r"name\s+(.+?)\s+value\s+(.*)", args, re.IGNORECASE)
                        if not match:
                            raise ValueError("expected setoption name <name> value <value>")
                        self.settings = set_option(self.settings, *match.groups())
                    elif command == "ucinewgame":
                        self.discard()
                        self.game = object()
                        self.board = chess.Board()
                    elif command == "position":
                        board = parse_position(args.split())
                        self.discard()
                        self.board = board
                    elif command == "go":
                        self.start(args.split())
                    elif command == "stop":
                        self.stop()
                    elif command == "debug" and args in ("on", "off"):
                        self.settings = replace(self.settings, debug=args == "on")
                    elif command == "quit":
                        break
                except ValueError as exc:
                    self.send(f"info string {command}: {exc}")
                    if command == "go" and self.job is None:
                        fallback = min(self.board.legal_moves, default=None, key=lambda move: move.uci())
                        self.send(f"bestmove {fallback.uci() if fallback else '0000'}")
        finally:
            self.discard()
            if self.backend_lock.acquire(timeout=0.75):
                try:
                    self.backend.close(graceful=True)
                finally:
                    self.backend_lock.release()
            else:
                self.backend.close()
            for worker in self.jobs:
                worker.join(timeout=3.3)
            self.backend.close()


def main():
    filename = Path(__file__).resolve().parents[1] / "config.toml"
    try:
        settings = load_settings(filename)
    except (ValueError, OSError) as exc:
        print(f"Configuration ignored: {exc}", file=sys.stderr, flush=True)
        settings = Settings()
    Protocol(settings).run()
