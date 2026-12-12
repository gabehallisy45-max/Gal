from dataclasses import dataclass, field
import time

import chess.engine


@dataclass
class Budget:
    depth: int | None = None
    nodes: int | None = None
    seconds: float | None = None
    mate: int | None = None
    infinite: bool = False
    threads: int = 1
    started: float = field(default_factory=time.monotonic)
    used_nodes: int = 0
    depth_ceiling: int | None = None

    @property
    def remaining_time(self):
        if self.seconds is None:
            return None
        return max(0.0, self.seconds - (time.monotonic() - self.started))

    @property
    def remaining_nodes(self):
        if self.nodes is None:
            return None
        return max(0, self.nodes - self.used_nodes)

    def candidates(self, requested, legal):
        seconds = self.remaining_time
        nodes = self.remaining_nodes
        cap = requested
        if seconds is not None:
            if seconds < 0.035:
                cap = 1
            elif seconds < 0.10:
                cap = 2
            elif seconds < 0.25:
                cap = 4
        if nodes is not None:
            if nodes < 1200:
                cap = min(cap, 1)
            elif nodes < 6000:
                cap = min(cap, 2)
            elif nodes < 22000:
                cap = min(cap, 4)
        return min(cap, legal)

    def permits_verification(self):
        # A bounded second pass requires a shared wall-clock or node limit.
        if self.infinite or self.depth is not None or self.mate is not None:
            return False
        seconds, nodes = self.remaining_time, self.remaining_nodes
        if seconds is None and nodes is None:
            return False
        return (seconds is None or seconds >= 0.055) and (nodes is None or nodes >= 5000)

    def can_pause_primary(self, nodes):
        time_left, node_cap = self.remaining_time, self.nodes
        if time_left is not None and not 0.055 <= time_left <= 0.42 * self.seconds:
            return False
        if node_cap is not None and not 0.58 * node_cap <= nodes <= min(
            0.85 * node_cap, node_cap - 7000
        ):
            return False
        return True

    def limit(self, *, verification=False, slices=1):
        seconds, nodes = self.remaining_time, self.remaining_nodes
        if seconds is not None:
            # Leave time for the UCI round-trip and feature evaluation.
            seconds = max(0.001, seconds - min(0.025, seconds * 0.16))
            if verification:
                seconds /= slices
        if nodes is not None:
            # Stockfish can overshoot its UCI node target at polling boundaries.
            nodes = max(1, nodes - min(nodes // 10, 768 * self.threads))
            if verification:
                nodes = max(1, nodes // slices)
        return chess.engine.Limit(time=seconds, nodes=nodes, depth=self.depth or self.depth_ceiling, mate=self.mate)


def from_go(tokens, board, threads):
    values = {}
    recognized = {"wtime", "btime", "winc", "binc", "movestogo",
                  "depth", "nodes", "movetime", "mate", "infinite", "searchmoves", "ponder"}
    root_moves = None
    index = 0
    while index < len(tokens):
        key = tokens[index]
        index += 1
        if key in ("infinite", "ponder"):
            values[key] = True
        elif key == "searchmoves":
            root_moves = []
            while index < len(tokens) and tokens[index] not in recognized:
                move = board.parse_uci(tokens[index])
                if move == chess.Move.null():
                    raise ValueError("null is not a search move")
                if move not in root_moves:
                    root_moves.append(move)
                index += 1
            if not root_moves:
                raise ValueError("searchmoves requires at least one legal move")
        elif key in recognized:
            if index >= len(tokens):
                raise ValueError(f"go {key} requires an integer")
            values[key] = max(0, int(tokens[index]))
            index += 1
        else:
            raise ValueError(f"unknown go argument {key}")

    seconds = None
    if "movetime" in values:
        seconds = max(0.001, values["movetime"] / 1000)
    elif not values.get("infinite"):
        side = "w" if board.turn else "b"
        if side + "time" in values:
            available = values[side + "time"] / 1000
            increment = values.get(side + "inc", 0) / 1000
            moves = max(1, values.get("movestogo", 30))
            allocation = available / moves + 0.75 * increment
            seconds = max(0.001, min(available * 0.42, available - 0.025, allocation))

    depth, nodes, mate = (max(1, values[key]) if key in values else None
                          for key in ("depth", "nodes", "mate"))
    infinite = bool(values.get("infinite")) or all(
        value is None for value in (seconds, depth, nodes, mate)
    )
    return Budget(depth, nodes, seconds, mate, infinite, threads), root_moves
