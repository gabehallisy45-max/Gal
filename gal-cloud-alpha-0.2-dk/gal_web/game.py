from dataclasses import dataclass, field
from secrets import token_urlsafe
import time

import chess
from fastapi import HTTPException

from .position import MAX_PLIES, color_name, export_pgn, position_view, push_legal


PRESETS = {
    "untimed": None,
    "1+0": (60, 0),
    "1+1": (60, 1),
    "2+1": (120, 1),
    "3+0": (180, 0),
    "3+2": (180, 2),
    "5+0": (300, 0),
    "5+5": (300, 5),
    "10+0": (600, 0),
    "10+5": (600, 5),
    "15+10": (900, 10),
    "30+0": (1800, 0),
}


@dataclass
class Game:
    board: chess.Board
    player: chess.Color
    preset: str
    id: str = field(default_factory=lambda: token_urlsafe(18))
    revision: int = 0
    result: str = "*"
    reason: str = ""
    analysis: dict | None = None
    clock_history: list = field(default_factory=list)

    def __post_init__(self):
        self.clock = None
        self.increment = 0
        if PRESETS[self.preset] is not None:
            base, self.increment = PRESETS[self.preset]
            self.clock = {chess.WHITE: float(base), chess.BLACK: float(base)}
        self.running_since = time.monotonic()
        self.check_outcome()

    def check_outcome(self):
        outcome = self.board.outcome()
        if outcome is not None:
            descriptions = {
                chess.Termination.CHECKMATE: "Checkmate",
                chess.Termination.STALEMATE: "Stalemate",
                chess.Termination.INSUFFICIENT_MATERIAL: "Insufficient material",
                chess.Termination.FIVEFOLD_REPETITION: "Fivefold repetition",
                chess.Termination.SEVENTYFIVE_MOVES: "75-move rule",
            }
            self.result = outcome.result()
            self.reason = descriptions.get(outcome.termination, "Game complete")

    def current_clock(self, now):
        if self.clock is None:
            return None
        values = self.clock.copy()
        if self.result == "*":
            turn = self.board.turn
            values[turn] = max(0.0, values[turn] - (now - self.running_since))
        return values

    def tick(self, now=None):
        if self.result != "*" or self.clock is None:
            return False
        turn = self.board.turn
        values = self.current_clock(time.monotonic() if now is None else now)
        if values[turn] > 0:
            return False
        self.clock = values
        winner = not turn
        if self.board.has_insufficient_material(winner):
            self.result = "1/2-1/2"
            self.reason = "Time expired · insufficient mating material"
        else:
            self.result = "1-0" if winner else "0-1"
            self.reason = f"{color_name(turn).capitalize()} ran out of time"
        self.revision += 1
        return True

    def require_active(self):
        if self.result != "*":
            raise HTTPException(409, "This game has ended.")

    def push(self, uci):
        now = time.monotonic()
        self.tick(now)
        self.require_active()
        if len(self.board.move_stack) >= MAX_PLIES:
            raise HTTPException(409, "This game reached the 500 half-move limit.")
        saved = self.clock.copy() if self.clock is not None else None
        elapsed = self.current_clock(now)
        color = self.board.turn
        push_legal(self.board, uci)
        self.clock_history.append(saved)
        if elapsed is not None:
            elapsed[color] += self.increment
            self.clock = elapsed
        self.running_since = now
        self.revision += 1
        self.check_outcome()
        if self.result == "*" and len(self.board.move_stack) == MAX_PLIES:
            self.result = "1/2-1/2"
            self.reason = "Casual game move limit"

    def undo(self):
        count = 0
        cursor = self.board.copy()
        while cursor.move_stack:
            cursor.pop()
            count += 1
            if cursor.turn == self.player:
                break
        if cursor.turn != self.player or count == 0:
            raise HTTPException(409, "There is no player move to undo.")
        for _ in range(count):
            self.board.pop()
            self.clock = self.clock_history.pop()
        self.running_since = time.monotonic()
        self.result, self.reason, self.analysis = "*", "", None
        self.revision += 1

    def end(self, action):
        self.tick()
        self.require_active()
        now = time.monotonic()
        clocks = self.current_clock(now)
        if action == "claim":
            if self.board.turn != self.player or not self.board.can_claim_draw():
                raise HTTPException(409, "No draw can be claimed at this position.")
            self.result, self.reason = "1/2-1/2", "Draw claimed"
        else:
            self.result = "0-1" if self.player else "1-0"
            self.reason = "You resigned"
        self.clock = clocks
        self.revision += 1

    def serialize(self):
        clocks = self.current_clock(time.monotonic())
        players = {"White": "You" if self.player else "Gal",
                   "Black": "Gal" if self.player else "You"}
        return {
            **position_view(self.board), "id": self.id, "revision": self.revision,
            "player": color_name(self.player), "turn": color_name(self.board.turn),
            "result": self.result, "reason": self.reason, "preset": self.preset,
            "clock": {"white": round(clocks[chess.WHITE] * 1000),
                      "black": round(clocks[chess.BLACK] * 1000),
                      "running": color_name(self.board.turn) if self.result == "*" else None}
                     if clocks is not None else None,
            "legal": [move.uci() for move in self.board.legal_moves]
                     if self.result == "*" and self.board.turn == self.player else [],
            "can_claim": self.result == "*" and self.board.turn == self.player
                         and self.board.can_claim_draw(),
            "last_analysis": self.analysis,
            "pgn": export_pgn(self.board, {**players, "Result": self.result, "Event": "Casual game vs Gal"}),
        }
