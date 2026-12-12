from dataclasses import dataclass

import chess

from .tactics import VALUES, king_pressure, material, passed_pawns, unit


@dataclass(frozen=True)
class Sacrifice:
    kind: str = "None"
    deficit: int = 0
    compensation: float = 0.0
    reasons: tuple[str, ...] = ()
    recovered: bool = False
    offered: bool = False


def _captured(board, move):
    if board.is_en_passant(move):
        return chess.PAWN
    return board.piece_type_at(move.to_square) if board.is_capture(move) else None


def classify(board, line, side, baseline_pressure, mate=False):
    if not line.moves:
        return Sacrifice()
    baseline = material(board, side)
    balances = [material(position, side) - baseline for position in line.positions]
    own_losses = []
    opponent_losses = []
    for index, move in enumerate(line.moves[:8]):
        position = line.positions[index]
        victim = _captured(position, move)
        if victim is None:
            continue
        if position.turn == side:
            opponent_losses.append((index, victim))
        else:
            own_losses.append((index, victim, move.to_square))
    if not own_losses:
        return Sacrifice()

    first, first_victim, target = own_losses[0]
    root = line.moves[0]
    post = line.positions[1]
    if first > 5:
        return Sacrifice()

    # An immediate capture must take the moved piece or exploit a newly legal capture.
    # A capture later in the PV must follow a voluntary commitment in that line.
    preexisting = False
    if first == 1 and root.to_square != target:
        before = board.copy(stack=False)
        before.turn = not side
        before.ep_square = None
        preexisting = before.is_legal(line.moves[first]) and not post.is_check()
        if preexisting and not _can_retreat(board, target):
            return Sacrifice()
    if first > 1:
        prior = line.moves[first - 1]
        if prior.to_square != target and root.to_square != target:
            return Sacrifice()
        if line.positions[first - 1].legal_moves.count() <= 1:
            return Sacrifice()

    trough = min(balances[first + 1:])
    deficit = -trough
    if deficit < 80:
        return Sacrifice()
    # Ignore routine exchanges with an immediate recapture. A significant
    # transformation (queen for two pieces, for example) still counts.
    if first + 2 < len(balances) and balances[first + 2] >= -55 and not mate:
        return Sacrifice()
    if first + 2 >= len(balances) and not mate:
        return Sacrifice()

    concessions = [(index, victim) for index, victim, _ in own_losses
                   if index <= first + 4 and balances[index + 1] <= -80]
    if not concessions:
        return Sacrifice()
    largest = max((victim for _, victim in concessions), key=VALUES.get)
    if sum(victim != chess.PAWN for _, victim in concessions) >= 2:
        kind = "Multi-piece sacrifice"
    elif largest == chess.ROOK and any(piece in (chess.KNIGHT, chess.BISHOP)
                                       for _, piece in opponent_losses):
        kind = "Exchange sacrifice"
    else:
        kind = f"{chess.piece_name(largest).capitalize()} sacrifice"
    # Retain the queen safeguard when a queen is one of multiple concessions.
    queen = any(piece == chess.QUEEN for _, piece in concessions)
    if queen and kind == "Multi-piece sacrifice":
        kind = "Multi-piece sacrifice (queen)"
    if first_victim == chess.PAWN and first > 1 and deficit == 100 and not mate and line.forcing < 0.5:
        return Sacrifice()

    tail = line.positions[-1]
    middle = line.positions[min(len(line.positions) - 1, first + 3)]
    pressure_gain = max(0.0, (king_pressure(middle, side) + king_pressure(tail, side)) / 2
                        - baseline_pressure)
    passed_gain = max(0.0, passed_pawns(tail, side) - passed_pawns(board, side))
    recovered = len(line.moves) >= first + 4 and balances[-1] >= -55
    reasons = []
    if mate:
        reasons.append("forced mate in objective analysis")
    if recovered:
        reasons.append("material recovered later in the PV")
    if pressure_gain >= 1.1:
        reasons.append("sustained king pressure in the PV")
    if passed_gain >= 0.35:
        reasons.append("advanced passed pawns in the PV")
    if line.forcing >= 1.25:
        reasons.append("multiple forcing moves in the PV")
    if queen and not recovered and balances[-1] >= -370 and line.captures >= 2:
        reasons.append("material transformation in the PV")
    compensation = unit(
        0.75 * mate + 0.52 * recovered + min(0.42, pressure_gain * 0.16)
        + min(0.31, passed_gain * 0.31) + min(0.28, line.forcing * 0.14)
        + 0.23 * ("material transformation in the PV" in reasons)
    )
    if preexisting and compensation < 0.45:
        return Sacrifice()
    return Sacrifice(kind, deficit, compensation, tuple(reasons), recovered)


def _can_retreat(board, square):
    for move in board.generate_legal_moves(from_mask=chess.BB_SQUARES[square]):
        after = board.copy(stack=False)
        after.push(move)
        if not after.is_attacked_by(after.turn, move.to_square):
            return True
    return False


def credible_offers(board, line):
    """Find newly capturable material where the defender's reply is legal."""
    if not line.moves:
        return ()
    position = line.positions[1]
    root = line.moves[0]
    before = board.copy(stack=False)
    before.turn = not board.turn
    before.ep_square = None
    offers = set()
    for reply in position.generate_legal_captures():
        victim = _captured(position, reply)
        if reply.to_square != root.to_square and before.is_legal(reply):
            if victim not in (chess.QUEEN, chess.ROOK) or not _can_retreat(board, reply.to_square):
                continue
        moved_gain = VALUES[_captured(board, root)] if board.is_capture(root) else 0
        if VALUES[victim] - moved_gain < 80:
            continue
        # A cheap, immediate recapture generally makes this a normal exchange.
        capturer = position.piece_type_at(reply.from_square)
        after = position.copy(stack=False)
        after.push(reply)
        recapturable = any(move.to_square == reply.to_square
                           for move in after.generate_legal_captures())
        if recapturable and VALUES[victim] - moved_gain - VALUES[capturer] < 80:
            continue
        offers.add(reply)
    return tuple(sorted(offers, key=chess.Move.uci))
