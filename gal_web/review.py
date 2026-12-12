"""Objective Stockfish review, independent from Gal's move-selection weights."""

import asyncio
from dataclasses import dataclass, field
from functools import cache
import json
from pathlib import Path
from secrets import token_urlsafe
import time

import chess
import chess.engine
from fastapi import HTTPException

from ace.candidates import Candidate
from ace.personality import PositionFeatures
from ace.search import BACKEND_ERRORS
from .pool import Job, line_view
from .position import export_pgn, position_view


LABELS = {
    "genius": ("Genius", "!!"),
    "amazing": ("Amazing", "!"),
    "top": ("Top", "★"),
    "superb": ("Consummate", "✓"),
    "solid": ("Solid", "•"),
    "theory": ("Theory", "▤"),
    "only": ("Only Move", "1"),
    "imprecise": ("Imprecise", "?!"),
    "error": ("Error", "?"),
    "overlooked": ("Overlooked", "×"),
    "horrible": ("Horrible", "??"),
    "unrated": ("Unrated", "–"),
}


@cache
def opening_references():
    data = Path(__file__).with_name("data") / "openings.json"
    book = json.loads(data.read_text(encoding="utf-8"))
    prefixes = {}
    # Prefer an exact opening name, otherwise use the closest named continuation.
    for line in sorted(book, key=lambda line: (len(line), line)):
        plies = line.split()
        for length in range(1, len(plies) + 1):
            prefixes.setdefault(" ".join(plies[:length]), book[line])
    return prefixes


def outcome_score(score, board):
    return score.wdl(model="sf16.1", ply=board.ply()).expectation()


def cp_loss(best, played):
    if best.is_mate() or played.is_mate():
        return None
    return max(0, best.score() - played.score())


def classify(board, best, played, alternative, opening=None):
    if board.legal_moves.count() == 1:
        return "only", "This was the only legal move."
    if best is None or played is None:
        return "unrated", "The engine did not complete comparable searches for both moves."

    loss = cp_loss(best.score, played.score)
    best_expected = outcome_score(best.score, board)
    played_expected = outcome_score(played.score, board)
    impact = max(0, best_expected - played_expected)
    keeps_mate = (best.score.is_mate() and best.score > chess.engine.Cp(0)
                  and played.score.is_mate() and played.score > chess.engine.Cp(0))
    lost_mate = best.score.is_mate() and best.score > chess.engine.Cp(0) and not keeps_mate
    allowed_mate = (played.score.is_mate() and played.score < chess.engine.Cp(0)
                    and not (best.score.is_mate() and best.score < chess.engine.Cp(0)))

    close = played.move == best.move or (loss is not None and loss <= 12) or keeps_mate
    if close and not allowed_mate:
        if played.score == chess.engine.Mate(1):
            return "top", "Delivers checkmate."
        if (played.depth >= 9 and len(played.pv) >= 4 and played_expected >= .52
                and not opening):
            sacrifice = PositionFeatures(board).measure(played).sacrifice
            if sacrifice.kind != "None" and sacrifice.compensation >= .52:
                return "genius", f"{sacrifice.kind}. " + (
                    "; ".join(sacrifice.reasons) if sacrifice.reasons else "The continuation showed compensation."
                )
        if alternative is not None and played.move == best.move and played.depth >= 8:
            other_expected = outcome_score(alternative.score, board)
            preserves_chance = other_expected <= .48 and best_expected >= .56
            finds_win = other_expected <= .74 and best_expected >= .85
            if best_expected - other_expected >= .17 and (preserves_chance or finds_win):
                return "amazing", "The strongest move by a wide margin in the completed search."
        if opening and not lost_mate:
            return "theory", f"Opening reference: {opening}."
        if keeps_mate and played.score < best.score:
            return "superb", "Keeps the forced mate with a longer continuation."
        return "top", "Matches or closely tracks the engine’s top line."

    if allowed_mate:
        return "horrible", "Allows a forced mate that the stronger move avoids."
    if lost_mate or (best_expected >= .83 and played_expected < .67 and impact >= .20):
        if played_expected < .28:
            return "horrible", "Gives up a winning position and leaves the opponent with the advantage."
        return "overlooked", "Misses a forced mate." if lost_mate else "Misses a winning opportunity shown by the engine."

    if loss is None:
        return "error", "The engine found a stronger way to resist the forced mate."
    if opening and loss <= 35:
        return "theory", f"Opening reference: {opening}."
    if loss <= 26:
        return "superb", "Very close to the engine’s strongest line."
    if loss <= 55 or (played_expected >= .80 and impact <= .035):
        return "solid", "Keeps most of the value of the stronger continuation."
    if loss <= 95:
        return "imprecise", "A more accurate continuation was available."
    if loss <= 185:
        return "error", "Gives up a meaningful part of the position’s value."
    return "horrible", "The engine found a substantially stronger continuation."


def inspect_move(backend, board, move, control, game_key, settings, seconds, max_depth):
    legal = board.legal_moves.count()
    next_board = board.copy(stack=False)
    next_board.push(move)
    deadline = time.monotonic() + seconds
    best = played = alternative = None
    if next_board.is_checkmate():
        # Checkmate in one is proven by the board rules.
        best = played = Candidate(move, chess.engine.Mate(1), (move,), 0)
    else:
        try:
            backend.ready(settings)
            remaining = max(.01, deadline - time.monotonic())
            primary = backend.analyse(
                board, chess.engine.Limit(time=remaining * .64, nodes=52_000, depth=max_depth),
                min(3, legal), control, game_key, timeout=remaining,
            )
            best = primary.candidates[0] if primary.candidates else primary.best
            if primary.candidates:
                played = next((line for line in primary.candidates if line.move == move), None)
                alternative = primary.candidates[1] if len(primary.candidates) > 1 else None
            if best is not None and best.move == move:
                played = best
            remaining = deadline - time.monotonic()
            if best is not None and played is None and remaining >= .045 and not control.stopped.is_set():
                comparison = backend.analyse(
                    board, chess.engine.Limit(time=remaining * .88, nodes=38_000, depth=max_depth),
                    2, control, game_key, root_moves=[best.move, move], timeout=remaining,
                )
                if len(comparison.candidates) == 2:
                    best = comparison.candidates[0]
                    played = next(line for line in comparison.candidates if line.move == move)
                    # A two-move recheck cannot establish a unique best move.
                    alternative = None
        except BACKEND_ERRORS:
            backend.close()
            raise

    opening = None
    if board.root().fen() == chess.STARTING_FEN:
        key = " ".join(ply.uci() for ply in (*board.move_stack, move))
        opening = opening_references().get(key)
    key, reason = classify(board, best, played, alternative, opening)
    label, symbol = LABELS[key]

    def view(line):
        value = line_view(board, line)
        if value is not None and value["depth"] == 0:
            value["depth"] = None
        return value

    return {
        "grade": key, "label": label, "symbol": symbol, "reason": reason,
        "uci": move.uci(), "san": board.san(move),
        "best": view(best), "played": view(played),
        "loss_cp": cp_loss(best.score, played.score) if best and played else None,
    }


@dataclass
class Review:
    board: chess.Board
    result: str
    id: str = field(default_factory=lambda: token_urlsafe(18))
    rows: list = field(default_factory=list)
    state: str = "running"
    detail: str = ""
    job: Job = field(default_factory=Job)
    finished: float | None = None

    def stop(self):
        if self.state == "running":
            self.job.cancel()
            self.state = "stopped"
            self.finished = time.monotonic()

    def serialize(self, include_position=False):
        result = {"id": self.id, "state": self.state, "detail": self.detail,
                  "total": len(self.board.move_stack), "moves": self.rows}
        if include_position:
            result["position"] = {**position_view(self.board),
                                  "pgn": export_pgn(self.board, {"Result": self.result})}
        return result

    async def run(self, pool, preferences):
        settings = pool.limits.engine(preferences)
        position = self.board.root()
        seconds = min(pool.limits.max_ms, pool.limits.review_ms) / 1000
        depth = min(pool.limits.max_depth, 15)
        try:
            for move in self.board.move_stack:
                if self.job.cancelled.is_set():
                    return

                def calculate(backend, seconds):
                    return inspect_move(backend, position, move, self.job.control, self.id,
                                        settings, seconds, depth)

                row = await pool.calculate(self.job, seconds, calculate)
                self.rows.append(row)
                position.push(move)
                # Let live play acquire an available worker between review moves.
                await asyncio.sleep(.035)
            self.state = "complete"
        except HTTPException as error:
            if self.state == "running":
                self.state = "error"
                self.detail = error.detail
        finally:
            self.finished = time.monotonic()
