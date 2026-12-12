from io import StringIO

import chess
import chess.pgn
from fastapi import HTTPException


MAX_PLIES = 500
PIECES = "pnbrqk"


def board_from_fen(fen):
    if fen is None:
        return chess.Board()
    try:
        if len(fen.split()) != 6:
            raise ValueError
        board = chess.Board(fen)
        if not board.is_valid() or board.fullmove_number > 9999 or board.halfmove_clock > 9999:
            raise ValueError
        return board
    except ValueError:
        raise HTTPException(422, "Enter a valid six-field standard chess FEN.") from None


def push_legal(board, uci):
    try:
        move = board.parse_uci(uci)
        if not move:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "That move is illegal in this position.") from None
    board.push(move)


class QuietPGN(chess.pgn.GameBuilder):
    def begin_variation(self):
        return chess.pgn.SKIP

    def end_variation(self):
        pass

    def handle_error(self, error):
        self.game.errors.append(error)


def board_from_pgn(pgn):
    stream = StringIO(pgn.strip())
    try:
        game = chess.pgn.read_game(stream, Visitor=QuietPGN)
        if game is None or game.errors or chess.pgn.read_game(stream, Visitor=QuietPGN) is not None:
            raise ValueError
        board = game.board()
        if type(board) is not chess.Board or board.chess960:
            raise ValueError
        board = board_from_fen(board.fen())
        for index, move in enumerate(game.mainline_moves()):
            if index >= MAX_PLIES or not board.is_legal(move):
                raise ValueError
            board.push(move)
        if not board.move_stack and "[" not in pgn:
            raise ValueError
        return board, game.headers
    except (ValueError, TypeError, RecursionError, HTTPException):
        raise HTTPException(422, "Load one valid standard chess PGN game with up to 500 half-moves.") from None


def history(board):
    cursor = board.root()
    rows = []
    for move in board.move_stack:
        captured = cursor.piece_type_at(move.to_square) if cursor.is_capture(move) else None
        if cursor.is_en_passant(move):
            captured = chess.PAWN
        row = {"uci": move.uci(), "san": cursor.san(move), "number": cursor.fullmove_number,
               "color": color_name(cursor.turn), "capture": PIECES[captured - 1] if captured else None}
        cursor.push(move)
        row["fen"] = cursor.fen(en_passant="fen")
        rows.append(row)
    return rows


def color_name(color):
    return "white" if color else "black"


def export_pgn(board, headers):
    game = chess.pgn.Game.from_board(board.copy())
    game.headers.update(headers)
    return game.accept(chess.pgn.StringExporter(headers=True, variations=False, comments=False))


def position_view(board):
    return {"initial_fen": board.root().fen(en_passant="fen"),
            "fen": board.fen(en_passant="fen"), "history": history(board)}
