"""Private, untimed two-player chess rooms. No accounts, chat or public listings."""
from collections import deque
from dataclasses import dataclass, field
from secrets import token_urlsafe, compare_digest
from time import monotonic

import chess
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict

from .position import MAX_PLIES, color_name, position_view, push_legal

TTL = 7200
MAX_ROOMS = 128
TOKEN = r"^[A-Za-z0-9_-]{43}$"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Join(Input):
    code: str = Field(pattern=TOKEN)


class Seat(Input):
    token: str = Field(pattern=TOKEN)


class Revision(Seat):
    revision: int = Field(ge=0)


class Move(Revision):
    uci: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")


@dataclass
class Room:
    id: str = field(default_factory=lambda: token_urlsafe(32))
    invite: str = field(default_factory=lambda: token_urlsafe(32))
    white: str = field(default_factory=lambda: token_urlsafe(32))
    black: str | None = None
    board: chess.Board = field(default_factory=chess.Board)
    revision: int = 0
    result: str = "*"
    reason: str = ""
    last: float = field(default_factory=monotonic)


def friend_router():
    router = APIRouter(prefix="/api/friends")
    rooms: dict[str, Room] = {}
    attempts: dict[str, deque] = {}

    def prune():
        now = monotonic()
        for key, room in list(rooms.items()):
            if now - room.last > TTL:
                del rooms[key]
        for ip, recent in list(attempts.items()):
            while recent and now - recent[0] > 60:
                recent.popleft()
            if not recent:
                del attempts[ip]

    def limit(request):
        prune()
        ip = request.client.host if request.client else "unknown"
        if ip not in attempts and len(attempts) >= 2048:
            raise HTTPException(429, "Try again shortly.")
        recent = attempts.setdefault(ip, deque())
        if len(recent) >= 12:
            raise HTTPException(429, "Too many room requests. Try again in a minute.")
        recent.append(monotonic())

    def get_room(room_id):
        prune()
        room = rooms.get(room_id)
        if room is None:
            raise HTTPException(404, "This game expired or no longer exists.")
        return room

    def authorize(room, token):
        if compare_digest(room.white, token):
            return chess.WHITE
        if room.black and compare_digest(room.black, token):
            return chess.BLACK
        raise HTTPException(403, "You do not have a seat in this game.")

    def view(room, color):
        room.last = monotonic()
        return {**position_view(room.board), "id": room.id,
                "color": color_name(color), "turn": color_name(room.board.turn),
                "revision": room.revision, "joined": room.black is not None,
                "result": room.result, "reason": room.reason,
                "legal": [m.uci() for m in room.board.legal_moves]
                if room.black and room.result == "*" and room.board.turn == color else [],
                "can_claim": bool(room.black and room.result == "*" and
                                  room.board.turn == color and room.board.can_claim_draw()),
                "invite": room.invite if color == chess.WHITE and not room.black else None}

    def check_turn(room, color, revision):
        if revision != room.revision:
            raise HTTPException(409, "The game changed. Refresh and try again.")
        if not room.black or room.result != "*":
            raise HTTPException(409, "The game is not active.")
        if room.board.turn != color:
            raise HTTPException(409, "It is not your turn.")

    @router.post("/create", status_code=201)
    async def create(request: Request):
        limit(request)
        if len(rooms) >= MAX_ROOMS:
            raise HTTPException(503, "Friend games are full. Try again later.")
        room = Room()
        rooms[room.id] = room
        return {"token": room.white, "game": view(room, chess.WHITE)}

    @router.post("/join")
    async def join(request: Request, value: Join):
        limit(request)
        room = next((r for r in rooms.values() if compare_digest(r.invite, value.code)), None)
        if room is None or room.black:
            raise HTTPException(404, "This invitation is invalid, expired, or already used.")
        room.black = token_urlsafe(32)
        room.revision += 1
        return {"token": room.black, "game": view(room, chess.BLACK)}

    @router.post("/{room_id}/state")
    async def state(room_id: str, value: Seat):
        room = get_room(room_id)
        return view(room, authorize(room, value.token))

    @router.post("/{room_id}/move")
    async def move(room_id: str, value: Move):
        room = get_room(room_id)
        color = authorize(room, value.token)
        check_turn(room, color, value.revision)
        push_legal(room.board, value.uci)
        room.revision += 1
        outcome = room.board.outcome(claim_draw=False)
        if outcome:
            room.result = outcome.result()
            room.reason = outcome.termination.name.replace("_", " ").capitalize()
        elif len(room.board.move_stack) >= MAX_PLIES:
            room.result = "1/2-1/2"
            room.reason = "Server move limit (500 half-moves)"
        return view(room, color)

    @router.post("/{room_id}/claim")
    async def claim(room_id: str, value: Revision):
        room = get_room(room_id)
        color = authorize(room, value.token)
        check_turn(room, color, value.revision)
        if not room.board.can_claim_draw():
            raise HTTPException(409, "No draw can be claimed.")
        room.result, room.reason = "1/2-1/2", "Draw claimed"
        room.revision += 1
        return view(room, color)

    @router.post("/{room_id}/resign")
    async def resign(room_id: str, value: Revision):
        room = get_room(room_id)
        color = authorize(room, value.token)
        if value.revision != room.revision or not room.black or room.result != "*":
            raise HTTPException(409, "The game is not active or has changed.")
        room.result = "0-1" if color else "1-0"
        room.reason = color_name(color).capitalize() + " resigned"
        room.revision += 1
        return view(room, color)

    return router
