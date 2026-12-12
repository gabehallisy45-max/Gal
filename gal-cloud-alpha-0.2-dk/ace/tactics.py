from dataclasses import dataclass

import chess


VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MAJORS = (chess.ROOK, chess.QUEEN)
MINORS = (chess.KNIGHT, chess.BISHOP)


def unit(value):
    return max(0.0, min(1.0, value))


def material(board, color):
    return sum(value * (len(board.pieces(piece, color)) - len(board.pieces(piece, not color)))
               for piece, value in VALUES.items())


def enemy_region(board, side):
    ksq = board.king(not side)
    if ksq is None:
        return None, chess.SquareSet()
    return ksq, chess.SquareSet(chess.BB_KING_ATTACKS[ksq]) | chess.SquareSet.from_square(ksq)


def king_pressure(board, side):
    king, ring = enemy_region(board, side)
    if king is None:
        return 0.0
    enemy = not side
    attackers = chess.SquareSet()
    pressure = 0.0
    empty_or_attacker = ~chess.SquareSet(board.occupied_co[enemy])
    for square in ring:
        sources = board.attackers(side, square) & ~board.pieces(chess.KING, side)
        defenders = board.attackers(enemy, square) & ~board.pieces(chess.KING, enemy)
        attackers |= sources
        if sources:
            pressure += 0.56 + 0.48 * (len(sources) >= 2)
            if square in empty_or_attacker and len(sources) > len(defenders):
                pressure += 0.34
    if not attackers:
        return 0.0

    mobility = 0
    for square in ring & empty_or_attacker:
        if not board.attackers(side, square, occupied=board.occupied ^ chess.BB_SQUARES[king]):
            mobility += 1
    file, rank = chess.square_file(king), chess.square_rank(king)
    front = rank + (1 if enemy == chess.WHITE else -1)
    cover = 0
    open_files = 0.0
    sliders = board.pieces(chess.ROOK, side) | board.pieces(chess.QUEEN, side)
    for column in range(max(0, file - 1), min(8, file + 2)):
        mask = chess.SquareSet(chess.BB_FILES[column])
        if 0 <= front < 8 and chess.square(column, front) in board.pieces(chess.PAWN, enemy):
            cover += 1
        if sliders & mask and not board.pieces(chess.PAWN, side) & mask:
            open_files += 0.35 if board.pieces(chess.PAWN, enemy) & mask else 0.75
    diagonals = 0
    for square in attackers & (board.pieces(chess.BISHOP, side) | board.pieces(chess.QUEEN, side)):
        diagonals += any(chess.square_file(square) != chess.square_file(target)
                         and chess.square_rank(square) != chess.square_rank(target)
                         for target in board.attacks(square) & ring)
    return (pressure + 0.6 * min(5, len(attackers)) + open_files
            + 0.25 * diagonals + 0.28 * (3 - cover) + 0.18 * max(0, 4 - mobility))


@dataclass(frozen=True)
class Patterns:
    threats: frozenset
    pins: frozenset
    forks: frozenset
    xrays: frozenset
    overloads: frozenset
    back_rank: bool
    promotion: bool


def patterns(board, side):
    enemy = not side
    threats, pins, forks, xrays = set(), set(), set(), set()
    duties = {}
    for target in chess.SquareSet(board.occupied_co[enemy]):
        victim = board.piece_type_at(target)
        attackers = board.attackers(side, target)
        if victim != chess.KING and board.is_pinned(enemy, target):
            pins.add(target)
        if not attackers or victim == chess.KING:
            continue
        legal_shape = [source for source in attackers
                       if target in board.pin(side, source)]
        defenders = {source for source in board.attackers(enemy, target)
                     if target in board.pin(enemy, source)}
        if any(not defenders or VALUES[board.piece_type_at(source)] < VALUES[victim]
               for source in legal_shape):
            threats.add(target)
        if len(defenders) == 1 and legal_shape and victim != chess.PAWN:
            defender = next(iter(defenders))
            duties.setdefault(defender, set()).add(target)
    targets = chess.SquareSet(threats)
    king, ring = enemy_region(board, side)
    if king is not None:
        targets.add(king)
    for square in chess.SquareSet(board.occupied_co[side]):
        piece = board.piece_type_at(square)
        attacks = board.attacks(square) & board.pin(side, square)
        valuables = {target for target in attacks & targets
                     if board.piece_type_at(target) != chess.PAWN}
        if piece != chess.KING and len(valuables) >= 2:
            forks.add((square, tuple(sorted(valuables))))
        if piece in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for target in attacks & board.occupied_co[enemy]:
                victim = board.piece_type_at(target)
                if victim == chess.PAWN:
                    continue
                # Reveal a second target behind the first piece on the same ray.
                occupied = board.occupied ^ chess.BB_SQUARES[target]
                behind = board.attacks_mask(square) ^ _slider_attacks(piece, square, occupied)
                behind &= int(chess.ray(square, target)) & board.occupied_co[enemy]
                for second in chess.SquareSet(behind):
                    other = board.piece_type_at(second)
                    if victim == chess.KING or other in MAJORS or other == chess.KING:
                        xrays.add((square, target, second))

    back_rank = False
    if king is not None and chess.square_rank(king) == (7 if enemy == chess.BLACK else 0):
        exits = [square for square in ring if chess.square_rank(square) != chess.square_rank(king)]
        sealed = all(board.color_at(square) == enemy or board.is_attacked_by(side, square)
                     for square in exits)
        entry = any(board.attacks(square) & ring & chess.BB_RANKS[chess.square_rank(king)]
                    for piece in MAJORS for square in board.pieces(piece, side))
        back_rank = sealed and entry
    promotion_rank = 6 if side == chess.WHITE else 1
    promotion = any(board.piece_at(square + (8 if side else -8)) is None
                    for square in board.pieces(chess.PAWN, side) & chess.BB_RANKS[promotion_rank])
    return Patterns(frozenset(threats), frozenset(pins), frozenset(forks),
                    frozenset(xrays), frozenset(key for key, items in duties.items() if len(items) > 1),
                    back_rank, promotion)


def _slider_attacks(piece, square, occupied):
    attacks = 0
    if piece in (chess.BISHOP, chess.QUEEN):
        attacks |= chess.BB_DIAG_ATTACKS[square][chess.BB_DIAG_MASKS[square] & occupied]
    if piece in (chess.ROOK, chess.QUEEN):
        attacks |= chess.BB_RANK_ATTACKS[square][chess.BB_RANK_MASKS[square] & occupied]
        attacks |= chess.BB_FILE_ATTACKS[square][chess.BB_FILE_MASKS[square] & occupied]
    return attacks


def passed_pawns(board, side):
    enemies = board.pieces(chess.PAWN, not side)
    score = 0.0
    for square in board.pieces(chess.PAWN, side):
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        enemy_ahead = any(abs(chess.square_file(other) - file) <= 1
                          and (chess.square_rank(other) - rank) * (1 if side else -1) > 0
                          for other in enemies)
        if not enemy_ahead:
            progress = rank if side else 7 - rank
            score += (progress / 6) ** 2
    return score


def activity(board, side):
    own = board.occupied_co[side]
    return sum((board.attacks_mask(square) & ~own).bit_count()
               for piece in (*MINORS, *MAJORS) for square in board.pieces(piece, side))


@dataclass
class Line:
    positions: list
    moves: list
    forcing: float
    captures: int
    replies: int
    discovered: bool
    tactical_events: int
    sequences: tuple[str, ...]


def inspect_line(board, pv, side, max_plies=16):
    position = board.copy(stack=False)
    snapshots = [position]
    moves = []
    forcing = 0.0
    captures = tactical_events = 0
    discovered = False
    replies = 0
    for ply, move in enumerate(pv[:max_plies]):
        if not position.is_legal(move):
            break
        own = position.turn == side
        capture = position.is_capture(move)
        position = position.copy(stack=False)
        position.push(move)
        moves.append(move)
        snapshots.append(position)
        if ply == 0:
            replies = position.legal_moves.count()
        if own:
            captures += capture
            if ply < 8 and position.is_check():
                evasions = position.legal_moves.count()
                checkers = position.checkers()
                meaningful = evasions <= 3 or len(checkers) >= 2
                forcing += (1.0 if meaningful else 0.18) / (1 + ply * 0.20)
                discovered |= meaningful and any(square != move.to_square for square in checkers)
                tactical_events += int(meaningful and ply > 0)
            elif ply < 8 and capture:
                tactical_events += 1
    sequences = _forcing_sequences(snapshots, moves)
    return Line(snapshots, moves, forcing, captures, replies, discovered, tactical_events, sequences)


def _forcing_sequences(positions, moves):
    labels = set()
    for index in range(0, min(len(moves) - 2, 8), 2):
        before, after, defense = positions[index:index + 3]
        attack, response, followup = moves[index:index + 3]
        if defense.is_capture(followup):
            target = followup.to_square
            formerly_defended = response.from_square in after.attackers(after.turn, target)
            remains_defended = response.to_square in defense.attackers(after.turn, target)
            if after.is_check() and formerly_defended and not remains_defended:
                labels.add("forcing move deflects a defender in the PV")
            if index and positions[index - 1].is_capture(moves[index - 1]):
                if after.is_check() and not before.is_capture(attack):
                    labels.add("intermediate check before a capture in the PV")
        if after.is_check() and attack.to_square not in after.checkers():
            labels.add("clearance opens a checking line in the PV")
        if (after.is_check() and attack.to_square == response.to_square
                and response.to_square == followup.to_square and defense.is_capture(followup)):
            labels.add("forcing offer draws a piece onto a capture square in the PV")
    return tuple(sorted(labels))
