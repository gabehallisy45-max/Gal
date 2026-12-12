from dataclasses import replace
import subprocess

import chess.engine

from .dk import choose_dk
from .personality import PositionFeatures, bonus
from .selection import Decision, Verification, objective_rejection, select


BACKEND_ERRORS = (chess.engine.EngineError, OSError, TimeoutError, subprocess.SubprocessError)


def _leader(analysis, fallback, reason, budget):
    best = analysis.best
    move = analysis.bestmove or (best.move if best else fallback)
    return Decision(move, best, best, reason=reason, nodes=budget.used_nodes)


def _verify(backend, board, candidate, budget, control, game, slices):
    position = board.copy()
    position.push(candidate.move)
    if position.is_game_over():
        return Verification("not needed")
    count = min(3, position.legal_moves.count())
    limit = budget.limit(verification=True, slices=slices)
    if limit.time is not None and limit.time < 0.018:
        return Verification("not run")
    analysis = backend.analyse(position, limit, count, control, game,
                               timeout=budget.remaining_time)
    budget.used_nodes += analysis.nodes
    leader = analysis.best
    if leader is not None and leader.score.is_mate() and leader.score > chess.engine.Cp(0):
        return Verification("completed", -leader.score)
    if (not analysis.comparable or leader is None
            or (leader.depth < max(7, candidate.depth - 4) and not leader.score.is_mate())):
        return Verification("inconclusive")
    return Verification("completed", -leader.score, analysis.candidates)


def _features(board, candidates, settings, context, control):
    best = max(candidates, key=lambda line: (line.score, -line.rank))
    measured = {}
    promising = []
    for candidate in candidates:
        if control.stopped.is_set():
            break
        rejection = objective_rejection(best.score, candidate.score, settings.style, board.is_check())
        if rejection and not settings.debug:
            continue
        features = context.measure(candidate)
        measured[candidate.move] = features
        if candidate.move == best.move or rejection or candidate.score.is_mate():
            continue
        queen = ("queen" in features.sacrifice.kind.lower() or
                 any(board.piece_type_at(
                         candidate.move.from_square if reply.to_square == candidate.move.to_square
                         else reply.to_square
                     ) == chess.QUEEN for reply in features.offers))
        concession = features.sacrifice.kind != "None" or bool(features.offers)
        attacking = ((features.pressure >= 0.25 and features.initiative >= 0.20)
                     or (features.tactical >= 0.43 and features.initiative >= 0.27))
        if concession or attacking:
            value = bonus(features, settings.style, context.phase)
            promising.append((queen, concession, value, -candidate.rank, candidate))

    return measured, promising


def choose(backend, board, settings, budget, control, game, root_moves=None,
           error=lambda message: None, progress=None):
    legal = sorted(board.legal_moves if root_moves is None else root_moves, key=lambda move: move.uci())
    # Claimable draws are left to the GUI. Preserve history in all backend calls.
    if not legal:
        return Decision(None, reason="no legal moves")
    fallback = legal[0]
    if board.is_game_over(claim_draw=False):
        return Decision(fallback, reason="legal move in an automatically drawn position")
    if len(legal) == 1 and not budget.infinite:
        return Decision(fallback, reason="only legal move in the search")
    if control.stopped.is_set():
        return Decision(fallback, reason="stopped before analysis")

    if settings.profile == "DK":
        try:
            backend.ready(settings)
            if budget.remaining_time == 0 or control.stopped.is_set():
                return Decision(fallback, reason="search cancelled or budget elapsed")
            analysis = backend.analyse(board, budget.limit(), len(legal), control, game,
                                       root_moves=legal, timeout=budget.remaining_time, progress=progress)
            budget.used_nodes += analysis.nodes
            return choose_dk(analysis, board, legal, budget.used_nodes)
        except BACKEND_ERRORS as exc:
            backend.close()
            error(f"DK backend: {exc}")
            partial = getattr(exc, "partial", None)
            if partial is not None:
                budget.used_nodes += partial.nodes
                return choose_dk(partial, board, legal, budget.used_nodes)
            return Decision(fallback, reason="legal fallback after DK backend failure; rating unverified")

    context = None

    def reserve_check(candidates, nodes):
        nonlocal context
        if control.stopped.is_set() or not budget.can_pause_primary(nodes):
            return False
        context = context or PositionFeatures(board)
        _, targets = _features(board, candidates, settings, context, control)
        return bool(targets)

    try:
        backend.ready(settings)
        if control.stopped.is_set() or budget.remaining_time == 0:
            return Decision(fallback, reason="search budget elapsed before analysis")
        count = budget.candidates(settings.candidates, len(legal))
        reserve = budget.permits_verification() and count > 1
        analysis = backend.analyse(board, budget.limit(), count, control, game,
                                   root_moves=root_moves, timeout=budget.remaining_time,
                                   progress=progress, reserve_check=reserve_check if reserve else None)
        budget.used_nodes += analysis.nodes
    except BACKEND_ERRORS as exc:
        backend.close()
        error(f"backend: {exc}")
        partial = getattr(exc, "partial", None)
        if partial is not None:
            budget.used_nodes += partial.nodes
            return _leader(partial, fallback, "best available after backend failure", budget)
        return Decision(fallback, reason="legal fallback after backend failure")

    if control.stopped.is_set():
        return _leader(analysis, fallback, "objective leader after interruption", budget)
    if (not analysis.comparable or len(analysis.candidates) < 2
            or max(line.depth for line in analysis.candidates) < 5):
        return _leader(analysis, fallback, "objective leader from available analysis", budget)

    context = context or PositionFeatures(board)
    measured, promising = _features(board, analysis.candidates, settings, context, control)
    verification = {}
    one = ((budget.remaining_nodes is not None and budget.remaining_nodes < 70000)
           or (budget.remaining_time is not None and budget.remaining_time < 0.18))
    targets = sorted(promising, key=lambda item: item[:4], reverse=True)[:1 if one else 2]
    for index, (_, _, _, _, candidate) in enumerate(targets):
        if not budget.permits_verification() or control.stopped.is_set():
            break
        try:
            verification[candidate.move] = _verify(backend, board, candidate, budget, control,
                                                   game, len(targets) - index)
        except BACKEND_ERRORS as exc:
            backend.close()
            error(f"verification backend: {exc}")
            partial = getattr(exc, "partial", None)
            if partial is not None:
                budget.used_nodes += partial.nodes
            verification[candidate.move] = Verification("inconclusive")
            break
    if control.stopped.is_set():
        return _leader(analysis, fallback, "objective leader after interruption", budget)
    return replace(select(board, analysis.candidates, settings, context, measured, verification,
                          analysis.latest),
                   nodes=budget.used_nodes)
