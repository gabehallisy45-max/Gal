"""Deliberately inaccurate play with a preference for bad queen sacrifices."""
import random

import chess

from .selection import Decision, Evaluation, objective_loss

BLUNDER_CHANCE = 0.50
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def queen_blunders(board, legal):
    """Only offer a queen that the opponent can legally capture for a large net gain."""
    side = board.turn
    offers = []
    for move in legal:
        if board.piece_type_at(move.from_square) != chess.QUEEN:
            continue
        captured = VALUES.get(board.piece_type_at(move.to_square), 0)
        after = board.copy(stack=False)
        after.push(move)
        if after.is_game_over():
            continue
        for reply in after.legal_moves:
            if reply.to_square != move.to_square or not after.is_capture(reply):
                continue
            recapture_value = VALUES.get(after.piece_type_at(reply.from_square), 0)
            taken = after.copy(stack=False)
            taken.push(reply)
            if taken.is_game_over():
                # A queen sacrifice that forces a draw or wins is not the intended joke.
                if not taken.is_checkmate() or taken.turn != side:
                    continue
            recaptures = [r for r in taken.legal_moves
                          if r.to_square == reply.to_square and taken.is_capture(r)]
            recovery = recapture_value if recaptures else 0
            if reply.promotion:
                recovery = VALUES[reply.promotion] if recaptures else 0
            if 900 - captured - recovery >= 500:
                offers.append(move)
                break
    return offers


def bad_move(board, best, candidate):
    """Match the negative grades in gal_web.review, with no fabricated scores."""
    if candidate.move == best.move or candidate.score >= best.score:
        return False
    best_score, score = best.score, candidate.score
    zero = chess.engine.Cp(0)
    if score.is_mate() and score > zero:
        return False  # A retained winning mate is still a good move.
    if score.is_mate() and score < zero and not (
            best_score.is_mate() and best_score < zero):
        return True
    if best_score.is_mate() or score.is_mate():
        return True
    loss = best_score.score() - score.score()
    best_expected = best_score.wdl(model="sf16.1", ply=board.ply()).expectation()
    played_expected = score.wdl(model="sf16.1", ply=board.ply()).expectation()
    impact = max(0, best_expected - played_expected)
    if best_expected >= .83 and played_expected < .67 and impact >= .20:
        return True
    return loss > 55 and not (played_expected >= .80 and impact <= .035)


def choose_dk(analysis, board, legal, nodes):
    legal = tuple(legal)
    legal_set = set(legal)
    offers = set(queen_blunders(board, legal))
    # Use one equal-depth group; do not compare shallow and deep scores.
    lines = tuple(c for c in analysis.candidates if c.move in legal_set)
    if not lines or len({c.depth for c in lines}) != 1:
        lines = tuple(c for c in analysis.latest if c.move in legal_set)
        if not lines or len({c.depth for c in lines}) != 1 or not any(c.rank == 1 for c in lines):
            lines = ()
    if lines and any(c.rank == 1 for c in lines):
        best = max(lines, key=lambda c: (c.score, -c.rank))
        poor = [c for c in lines if bad_move(board, best, c)]
        # A verified bad queen offer is preferred on half of eligible turns.
        queen = [c for c in poor if c.move in offers]
        if poor:
            if queen and random.random() < BLUNDER_CHANCE:
                selected = random.choice(queen)
                reason = "DK: deliberately blunders the queen"
            else:
                selected = min(poor, key=lambda c: (c.score, c.move.uci()))
                reason = "DK: deliberately selects a negatively rated move"
        else:
            # If the position has no demonstrably bad move, select the weakest
            # evaluated alternative. Never claim a negative grade without evidence.
            alternatives = [c for c in lines if c.move != best.move]
            selected = min(alternatives, key=lambda c: (c.score, c.move.uci())) if alternatives else None
            reason = "DK: weakest available alternative; no negative grade established"
        if selected is not None:
            evaluations = tuple(Evaluation(c, objective_loss(best.score, c.score),
                                           rejection="" if bad_move(board, best, c)
                                           else "not established as a bad move")
                                for c in sorted(lines, key=lambda c: c.rank))
            return Decision(selected.move, selected, best, evaluations, reason, nodes)
    # Incomplete search: prefer a legal queen offer or a non-leader, not the
    # objective best move. This is explicitly unverified.
    best = analysis.best
    leader = analysis.bestmove or (best.move if best is not None else None)
    alternatives = [m for m in legal if m != leader]
    candidates = [m for m in alternatives if m in offers] or alternatives or list(legal)
    return Decision(random.choice(candidates), None, best,
                    reason="DK: incomplete search; bad-move rating unverified", nodes=nodes)
