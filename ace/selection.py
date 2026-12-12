from dataclasses import dataclass

import chess.engine

import chess

from .candidates import Candidate
from .personality import Features, bonus


ZERO = chess.engine.Cp(0)
MATE_VALUE = 20000


@dataclass(frozen=True)
class Verification:
    status: str
    score: chess.engine.Score | None = None
    replies: tuple = ()


@dataclass(frozen=True)
class Evaluation:
    candidate: Candidate
    loss: int | None
    features: Features = Features()
    personality: float = 0.0
    combined: float = 0.0
    rejection: str = ""
    verification: Verification = Verification("not run")


@dataclass(frozen=True)
class Decision:
    move: chess.Move | None
    candidate: Candidate | None = None
    best: Candidate | None = None
    evaluations: tuple[Evaluation, ...] = ()
    reason: str = ""
    nodes: int = 0


def objective_loss(best, score):
    if best.is_mate() or score.is_mate():
        return 0 if best == score else None
    return max(0, best.score() - score.score())


def objective_rejection(best, score, style, defending):
    if best.is_mate():
        if best > ZERO and score < best:
            return "preserve the fastest detected winning mate"
        if best < ZERO and score < best:
            return "prefer the longest resistance to forced mate"
        return ""
    if score.is_mate():
        return "allows detected forced mate" if score < ZERO else ""

    baseline, value = best.score(), score.score()
    tolerance = style.loss
    if baseline <= -170 or defending:
        tolerance = min(tolerance, 16)
    elif -95 <= baseline <= 55:
        tolerance = min(tolerance, 30 if baseline >= -55 else 22)
    if baseline - value > tolerance:
        return f"objective loss exceeds {tolerance} cp"
    if baseline >= 150 and value < 105:
        return "gives up a clear advantage"
    if baseline >= 85 and value < 46:
        return "drops a favorable position toward equality"
    if baseline >= -45 and value < -55:
        return "turns an approximately equal position clearly inferior"
    return ""


def select(board, candidates, settings, context, measured, verification=None,
           latest=()):
    verification = verification or {}
    best = max(candidates, key=lambda candidate: (candidate.score, -candidate.rank))
    fresh = {candidate.move: candidate.score for candidate in latest
             if candidate.depth > best.depth}
    anchor = max(best.score, fresh.get(best.move, best.score))
    style = settings.style
    defending = board.is_check() or anchor < chess.engine.Cp(-90)
    evaluations = []
    for candidate in sorted(candidates, key=lambda line: (line.rank, line.move.uci())):
        features = measured.get(candidate.move, Features())
        verified = verification.get(candidate.move, Verification("not run"))
        score = candidate.score
        if candidate.move == best.move:
            score = anchor
        elif candidate.move in fresh:
            score = min(score, fresh[candidate.move])
        before_verification = score
        if verified.score is not None and verified.status == "completed":
            # A shallower recheck can veto a candidate. It cannot promote it
            # above the primary score or replace the primary comparable PV.
            score = min(score, verified.score)
        rejection = objective_rejection(anchor, score, style, defending)
        if rejection and score != before_verification:
            rejection = f"verification: {rejection}"
        elif rejection and score != candidate.score:
            rejection = f"newer primary score: {rejection}"
        if verified.replies:
            features = context.with_defense(features, candidate, verified.replies)
        loss = objective_loss(anchor, score)
        raw = bonus(features, style, context.phase)
        concession = features.sacrifice
        queen = "queen" in concession.kind.lower()
        winning_mate = candidate.score.is_mate() and candidate.score > ZERO
        if not rejection and candidate.move != best.move and concession.kind != "None":
            if defending and not winning_mate and (queen or not concession.recovered):
                rejection = "position calls for accurate defense"
            elif not winning_mate and concession.compensation < (0.46 if queen else 0.25):
                rejection = "insufficient compensation in analyzed continuations"
            elif queen and not winning_mate:
                if verified.status == "inconclusive":
                    rejection = "queen sacrifice verification inconclusive"
                elif verified.status != "completed" and (
                    candidate.depth < 14 or len(candidate.pv) < 9 or concession.compensation < 0.63
                ):
                    rejection = "queen sacrifice needs stronger supporting analysis"
        if (not rejection and candidate.move != best.move and queen and not winning_mate
                and best.score > chess.engine.Cp(60) and score < chess.engine.Cp(20)):
            rejection = "queen sacrifice surrenders the advantage"

        penalty = 0.30 * min(loss or 0, style.near) + 0.95 * max(0, (loss or 0) - style.near)
        if best.score < chess.engine.Cp(-170):
            penalty = 2.2 * (loss or 0)
            raw *= 0.35
        elif defending:
            raw *= 0.58
        evaluations.append(Evaluation(candidate, loss, features, raw, raw - penalty, rejection, verified))

    def ordering(item):
        candidate = item.candidate
        value = anchor if candidate.move == best.move else candidate.score
        mate_priority = value.score(mate_score=MATE_VALUE) if value.is_mate() else 0
        return (-mate_priority, -round(item.combined, 8), -candidate.score.score(mate_score=MATE_VALUE),
                candidate.rank, candidate.move.uci())

    selected = min((item for item in evaluations if not item.rejection), key=ordering)
    features = selected.features
    reasons = (*features.sacrifice.reasons, *features.labels)
    if selected.candidate.move == best.move:
        reason = "; ".join(("objective leader retained", *dict.fromkeys(reasons[:2])))
    else:
        reason = "; ".join(dict.fromkeys(reasons[:4])) or "better bounded personality score"
    primary = next((line for line in latest if line.move == best.move and line.score == anchor
                    and line.depth > best.depth), best)
    output = primary if selected.candidate.move == best.move else selected.candidate
    return Decision(output.move, output, primary, tuple(evaluations), reason)
