from dataclasses import dataclass

import chess
import chess.engine


@dataclass(frozen=True)
class Candidate:
    move: chess.Move
    score: chess.engine.Score
    pv: tuple[chess.Move, ...]
    depth: int
    rank: int = 1


@dataclass(frozen=True)
class Analysis:
    candidates: tuple[Candidate, ...] = ()
    best: Candidate | None = None
    bestmove: chess.Move | None = None
    nodes: int = 0
    comparable: bool = False
    latest: tuple[Candidate, ...] = ()


class CandidateCollector:
    def __init__(self, board, legal, count):
        self.color = board.turn
        self.legal = set(legal)
        self.count = count
        self.current_depth = 0
        self.group = {}
        self.complete = ()
        self.leader = None
        self.nodes = 0

    def record(self, info):
        self.nodes = max(self.nodes, info.get("nodes", 0))
        pv = info.get("pv")
        depth = info.get("depth", 0)
        rank = info.get("multipv", 1)
        if not pv or pv[0] not in self.legal or "score" not in info or depth < self.current_depth:
            return
        if depth > self.current_depth:
            self.current_depth = depth
            self.group = {}
        if info.get("lowerbound") or info.get("upperbound"):
            self.group.pop(rank, None)
            return
        candidate = Candidate(pv[0], info["score"].pov(self.color), tuple(pv), depth, rank)
        self.group[rank] = candidate
        if rank == 1:
            self.leader = candidate
        if all(index in self.group for index in range(1, self.count + 1)):
            group = tuple(self.group[index] for index in range(1, self.count + 1))
            if len({line.move for line in group}) == self.count:
                self.complete = group

    def finish(self, bestmove):
        bestmove = bestmove if bestmove in self.legal else None
        best = self.leader
        by_move = {candidate.move: candidate for candidate in self.complete}
        if bestmove is not None and (best is None or best.move != bestmove):
            best = by_move.get(bestmove)
        if best is None and bestmove is None and self.complete:
            best = self.complete[0]
        comparable = False
        if self.complete and best and self.complete[0].move == best.move:
            previous = self.complete[0].score
            if previous.is_mate() or best.score.is_mate():
                comparable = previous == best.score
            else:
                comparable = abs(previous.score() - best.score.score()) <= 15
        return Analysis(self.complete, best, bestmove, self.nodes, comparable,
                        tuple(self.group.values()))
