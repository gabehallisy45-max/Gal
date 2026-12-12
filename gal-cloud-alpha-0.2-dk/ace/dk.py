"""Strong normal play interrupted by occasional deliberate queen blunders."""
import random

import chess

from .selection import Decision, Evaluation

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


def choose_dk(analysis, board, legal, nodes):
    best = analysis.best
    normal = analysis.bestmove or (best.move if best else legal[0])
    if normal not in legal:
        normal = legal[0]
    offers = queen_blunders(board, legal)
    if offers and random.random() < BLUNDER_CHANCE:
        move = random.choice(offers)
        line = next((c for c in (*analysis.candidates, *analysis.latest)
                     if c.move == move), None)
        # Do not invent a score for a deliberately chosen unsearched move.
        return Decision(move, line, best, reason="DK: deliberate random queen blunder; opponent can capture the queen", nodes=nodes)
    line = next((c for c in (*analysis.latest, *analysis.candidates)
                 if c.move == normal), None)
    if best is not None and best.move == normal:
        line = best
    return Decision(normal, line, best, (Evaluation(line, 0),) if line else (),
                    "DK: normal objective play", nodes)
