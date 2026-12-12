from dataclasses import dataclass, replace

import chess
import chess.engine

from . import tactics
from .sacrifice import Sacrifice, classify, credible_offers


@dataclass(frozen=True)
class Features:
    pressure: float = 0.0
    pressure_change: float = 0.0
    initiative: float = 0.0
    tactical: float = 0.0
    creativity: float = 0.0
    difficulty: float = 0.0
    positional: float = 0.0
    sacrifice: Sacrifice = Sacrifice()
    offers: tuple = ()
    labels: tuple = ()


class PositionFeatures:
    def __init__(self, board):
        self.board = board
        self.side = board.turn
        self.pressure = tactics.king_pressure(board, self.side)
        self.patterns = tactics.patterns(board, self.side)
        self.activity = tactics.activity(board, self.side)
        self.passed = tactics.passed_pawns(board, self.side)
        pieces = sum(len(board.pieces(piece, color)) for color in chess.COLORS
                     for piece in (*tactics.MINORS, *tactics.MAJORS))
        self.phase = 0.27 + 0.73 * tactics.unit((pieces - 2) / 9)

    def measure(self, candidate):
        board, side = self.board, self.side
        line = tactics.inspect_line(board, candidate.pv, side)
        if not line.moves:
            return Features()
        post = line.positions[1]
        patterns = tactics.patterns(post, side)
        gain = tactics.king_pressure(post, side) - self.pressure
        passed_gain = tactics.passed_pawns(post, side) - self.passed
        activity_gain = tactics.activity(post, side) - self.activity
        threats = patterns.threats - self.patterns.threats
        threat_score = 0.0
        for square in threats:
            piece = post.piece_type_at(square)
            threat_score += min(0.60, tactics.VALUES[piece] / 850)
        features = (
            (bool(patterns.pins - self.patterns.pins), "new pin", 0.25),
            (bool(patterns.forks - self.patterns.forks), "new fork pattern", 0.50),
            (bool(patterns.xrays - self.patterns.xrays), "new skewer or x-ray", 0.35),
            (bool(patterns.overloads - self.patterns.overloads), "overloaded defender", 0.25),
            (patterns.back_rank and not self.patterns.back_rank, "back-rank pressure", 0.37),
            (patterns.promotion and not self.patterns.promotion, "promotion threat", 0.42),
            (line.discovered, "forcing discovered check in the PV", 0.30),
            (len(threats) >= 2, "multiple newly attacked targets", 0.30),
        )
        tactical = tactics.unit(sum(weight for present, _, weight in features if present)
                                + min(0.34, max(0, line.tactical_events - 1) * 0.11
                                      + 0.13 * len(line.sequences)))
        initiative = tactics.unit(0.36 * threat_score + min(0.25, max(0, activity_gain) * 0.04)
                                  + min(0.35, line.forcing * 0.22))
        # Few legal moves alone are weak evidence, especially in endgames.
        difficulty = 0.16 if 0 < line.replies <= 3 and (gain > 1.0 or threat_score >= 0.35) else 0.0

        move = candidate.move
        piece = board.piece_type_at(move.from_square)
        quiet = not board.is_capture(move) and not post.is_check()
        direction = 1 if side else -1
        advance = (chess.square_rank(move.to_square) - chess.square_rank(move.from_square)) * direction
        uncommon = 0.0
        if quiet and (gain >= 0.7 or threat_score >= 0.28):
            uncommon += 0.27 + 0.19 * (advance < 0)
            uncommon += 0.18 * (piece in (chess.PAWN, chess.KING))
            uncommon += 0.13 * bool(self.patterns.threats & patterns.threats)
        if move.promotion and move.promotion != chess.QUEEN:
            queen = chess.Move(move.from_square, move.to_square, promotion=chess.QUEEN)
            if board.is_legal(queen):
                reference = board.copy(stack=False)
                reference.push(queen)
                # Special check geometry, or avoiding immediate stalemate.
                if (post.is_check() and not reference.is_check()) or reference.is_stalemate():
                    uncommon += 0.60

        mate = candidate.score.is_mate() and candidate.score > chess.engine.Cp(0)
        concession = classify(board, line, side, self.pressure, mate)
        offers = credible_offers(board, line)
        positional = tactics.unit(0.33 * max(0, passed_gain) + 0.023 * max(0, activity_gain)
                                  + 0.22 * concession.compensation)
        labels = [label for present, label, _ in features if present]
        labels.extend(line.sequences)
        if gain >= 0.65:
            labels.insert(0, "increased pressure around the enemy king")
        if threat_score >= 0.35:
            labels.append("new threats against enemy material")
        if uncommon >= 0.27 and quiet:
            labels.append("quiet move that increased pressure or created a threat")
        if initiative >= 0.40 and line.forcing >= 1.1:
            labels.append("forcing continuation in the PV")
        if passed_gain >= 0.35:
            labels.append("improved passed-pawn prospects")
        return Features(tactics.unit(gain / 4.2), gain, initiative, tactical,
                        tactics.unit(uncommon), difficulty, positional, concession,
                        offers, tuple(labels))

    def with_defense(self, base, candidate, replies):
        """Replies use the defender's point of view, strongest first."""
        if not replies:
            return base
        best = replies[0].score
        labels = base.labels
        difficulty = base.difficulty
        if len(replies) > 1:
            gaps = [best.score(mate_score=20000) - reply.score.score(mate_score=20000)
                    for reply in replies[1:]]
            distinct = sum(gap >= 35 for gap in gaps)
            if distinct:
                difficulty = max(difficulty, tactics.unit(sum(min(100, max(0, gap))
                                                            for gap in gaps) / (100 * len(gaps))))
                labels += (f"{distinct} sampled defensive replies lost at least 35 cp or a mate",)

        concession = base.sacrifice
        for reply in replies:
            close = best.score(mate_score=20000) - reply.score.score(mate_score=20000)
            if reply.move in base.offers and close <= 35:
                line = tactics.inspect_line(self.board, (candidate.move, *reply.pv), self.side)
                mate = reply.score.is_mate() and reply.score < chess.engine.Cp(0)
                found = classify(self.board, line, self.side, self.pressure, mate)
                if found.kind != "None" and (concession.kind == "None"
                                             or found.compensation > concession.compensation):
                    concession = replace(found, offered=reply.move != replies[0].move)
        return replace(base, difficulty=difficulty, sacrifice=concession, labels=labels)


def bonus(features, style, phase):
    # Pressure, initiative, and patterns often describe the same attack.
    attack = sorted((16 * features.pressure, 14 * features.initiative, 13 * features.tactical),
                    reverse=True)
    pressure_bonus = (attack[0] + 0.38 * attack[1] + 0.17 * attack[2]) * style.aggression
    creativity = 11 * features.creativity * style.creativity
    practical = 9 * features.difficulty * style.aggression
    positional = 7 * features.positional
    concession = features.sacrifice
    scale = style.queen if "queen" in concession.kind.lower() else 1.0
    sacrifice_bonus = min(32, 22 * concession.compensation * style.sacrifice * scale)
    return min(64.0, phase * (pressure_bonus + creativity + practical + positional)
               + sacrifice_bonus * (0.55 + 0.45 * phase))
