import asyncio
from collections import deque
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from secrets import choice, token_urlsafe
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

import chess
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.datastructures import Headers, MutableHeaders

from .game import Game, PRESETS
from .friends import friend_router
from .pool import Job, Pool
from .position import MAX_PLIES, board_from_fen, board_from_pgn, export_pgn, position_view, push_legal
from .review import Review, inspect_move
from .settings import Input, Limits, Preferences


COOKIE = "gal_session"
BODY_LIMIT = 65536
MOVE = r"^[a-h][1-8][a-h][1-8][qrbn]?$"
SearchID = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{8,64}$")]


class CreateGame(Input):
    color: Literal["white", "black", "random"] = "white"
    preset: Literal["untimed", "1+0", "1+1", "2+1", "3+0", "3+2", "5+0", "5+5", "10+0", "10+5", "15+10", "30+0"] = "untimed"
    fen: str | None = Field(None, max_length=128)


class Revision(Input):
    revision: int = Field(ge=0)


class EngineRequest(Revision):
    search_id: SearchID | None = None


class Cancel(Input):
    search_id: SearchID | None = None


class Move(Revision):
    uci: str = Field(pattern=MOVE)


class End(Revision):
    action: Literal["resign", "claim"]


class PositionInput(Input):
    fen: str | None = Field(None, max_length=128)
    pgn: str | None = Field(None, max_length=48000)


class AnalysisInput(Input):
    search_id: SearchID | None = None
    fen: str | None = Field(None, max_length=128)
    moves: list[Annotated[str, Field(pattern=MOVE)]] = Field(default_factory=list, max_length=MAX_PLIES)


class ReviewInput(AnalysisInput):
    result: Literal["*", "1-0", "0-1", "1/2-1/2"] | None = None


class SafetyHeaders:
    def __init__(self, app, origin):
        self.app = app
        self.origin = origin

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "same-origin"
                headers["X-Frame-Options"] = "SAMEORIGIN"
                headers["Content-Security-Policy"] = (
                    "default-src 'self'; base-uri 'none'; object-src 'none'; "
                    "script-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data:; frame-ancestors 'self'; form-action 'self'"
                )
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        if scope["path"].startswith("/api/") and scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            try:
                valid_origin = not origin or (
                    origin == self.origin if self.origin else urlsplit(origin).netloc == headers.get("host")
                )
            except ValueError:
                valid_origin = False
            if not valid_origin or headers.get("sec-fetch-site") == "cross-site":
                return await JSONResponse({"detail": "This request must come from Gal."}, 403)(
                    scope, receive, secured)
            data = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                data.extend(message.get("body", b""))
                if len(data) > BODY_LIMIT:
                    return await JSONResponse({"detail": "The request is too large."}, 413)(
                        scope, receive, secured)
                if not message.get("more_body", False):
                    break

            original = receive
            delivered = False

            async def body():
                nonlocal delivered
                if delivered:
                    return await original()
                delivered = True
                return {"type": "http.request", "body": bytes(data), "more_body": False}

            receive = body
        return await self.app(scope, receive, secured)


@dataclass
class Session:
    prefs: Preferences
    last: float = field(default_factory=time.monotonic)
    game: Game | None = None
    job: Job | None = None
    recent: deque = field(default_factory=deque)
    mutations: deque = field(default_factory=deque)
    cancelled_ids: deque = field(default_factory=lambda: deque(maxlen=16))
    review: Review | None = None
    recent_reviews: deque = field(default_factory=deque)

    def cancel(self):
        if self.job is not None:
            self.job.cancel()
            self.job = None


def rate_use(recent, cap, seconds=60):
    now = time.monotonic()
    while recent and recent[0] + seconds <= now:
        recent.popleft()
    if len(recent) >= cap:
        raise HTTPException(429, "Too many requests. Try again shortly.")
    recent.append(now)


def create_app(limits=None):
    limits = limits or Limits.load()
    sessions = {}
    new_sessions = {}
    pool = Pool(limits)
    active_reviews = set()

    def cleanup():
        oldest = time.monotonic() - limits.session_ttl
        for key, session in tuple(sessions.items()):
            if session.last < oldest:
                session.cancel()
                if session.review:
                    session.review.stop()
                del sessions[key]
            elif (session.review and session.review.finished is not None
                  and session.review.finished < time.monotonic() - 900):
                session.review = None
        stale = time.monotonic() - 60
        for ip, times in tuple(new_sessions.items()):
            if times and times[-1] < stale:
                del new_sessions[ip]

    @asynccontextmanager
    async def lifespan(_app):
        await pool.start()

        async def prune():
            while True:
                await asyncio.sleep(25)
                cleanup()

        timer = asyncio.create_task(prune())
        try:
            yield
        finally:
            timer.cancel()
            with suppress(asyncio.CancelledError):
                await timer
            for session in sessions.values():
                session.cancel()
                if session.review:
                    session.review.stop()
            await pool.close()
            if active_reviews:
                await asyncio.wait(tuple(active_reviews), timeout=1)

    app = FastAPI(title="Gal", version="0.2.0-alpha", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SafetyHeaders, origin=limits.origin)
    app.include_router(friend_router())
    app.state.pool = pool

    @app.exception_handler(RequestValidationError)
    async def validation(_request, _error):
        return JSONResponse({"detail": "Check the position, move, or settings and try again."}, 422)

    def session_for(request):
        key = request.cookies.get(COOKIE)
        if key is None or key not in sessions:
            raise HTTPException(401, "The local session expired. Reconnect to Gal.")
        session = sessions[key]
        if time.monotonic() - session.last >= limits.session_ttl:
            session.cancel()
            if session.review:
                session.review.stop()
            sessions.pop(key, None)
            raise HTTPException(401, "The local session expired. Reconnect to Gal.")
        session.last = time.monotonic()
        if request.method not in ("GET", "HEAD"):
            rate_use(session.mutations, 150)
        return session

    def game_for(session, game_id, revision=None):
        game = session.game
        if game is None or game.id != game_id:
            raise HTTPException(404, "That game is no longer available.")
        if game.tick():
            session.cancel()
        if revision is not None and revision != game.revision:
            raise HTTPException(409, "The game changed. Refresh the board and try again.")
        return game

    def start_job(session, request_id):
        if request_id is not None and request_id in session.cancelled_ids:
            raise HTTPException(409, "Search cancelled.")
        if session.job is not None:
            raise HTTPException(409, "A search is already running in this session.")
        rate_use(session.recent, limits.searches_per_minute)
        job = Job(request_id)
        session.job = job
        return job

    @app.get("/api/health")
    async def health(response: Response):
        if not pool.ready:
            response.status_code = 503
        return {"status": "ready" if pool.ready else "unavailable", "engine": "Gal", "version": "0.2.0-alpha"}

    @app.get("/api/config")
    async def config(request: Request, response: Response):
        try:
            session = session_for(request)
        except HTTPException:
            cleanup()
            ip = request.client.host if request.client else "unknown"
            if len(sessions) >= limits.sessions or (ip not in new_sessions and len(new_sessions) >= 2048):
                raise HTTPException(503, "Gal is busy. Try again shortly.")
            rate_use(new_sessions.setdefault(ip, deque()), 24)
            key = token_urlsafe(32)
            session = Session(limits.preferences(Preferences()))
            sessions[key] = session
            response.set_cookie(COOKIE, key, httponly=True, samesite="strict",
                                secure=limits.secure_cookie, path="/")
        if session.game and session.game.tick():
            session.cancel()
        return {"preferences": session.prefs, "defaults": limits.preferences(Preferences()),
                "limits": {"max_ms": limits.max_ms, "max_depth": limits.max_depth},
                "presets": list(PRESETS), "engine_ready": pool.ready,
                "game": session.game.serialize() if session.game else None}

    @app.put("/api/config")
    async def save_config(request: Request, value: Preferences):
        session = session_for(request)
        session.prefs = limits.preferences(value)
        return session.prefs

    @app.post("/api/games", status_code=201)
    async def create_game(request: Request, value: CreateGame):
        session = session_for(request)
        board = board_from_fen(value.fen)
        color = choice(chess.COLORS) if value.color == "random" else value.color == "white"
        session.cancel()
        session.game = Game(board, color, value.preset)
        return session.game.serialize()

    @app.get("/api/games/{game_id}")
    async def get_game(request: Request, game_id: str):
        session = session_for(request)
        return game_for(session, game_id).serialize()

    @app.post("/api/games/{game_id}/moves")
    async def play_move(request: Request, game_id: str, value: Move):
        session = session_for(request)
        game = game_for(session, game_id, value.revision)
        game.require_active()
        if game.board.turn != game.player:
            raise HTTPException(409, "It is Gal’s turn.")
        game.push(value.uci)
        session.cancel()
        return game.serialize()

    @app.post("/api/games/{game_id}/live-rating")
    async def live_rating(request: Request, game_id: str, value: EngineRequest):
        session = session_for(request)
        game = game_for(session, game_id, value.revision)
        if not game.board.move_stack or game.board.turn == game.player:
            raise HTTPException(409, "There is no new player move to rate.")
        position = game.board.copy()
        move = position.pop()
        if position.turn != game.player:
            raise HTTPException(409, "Only the player's latest move can be rated.")
        job = start_job(session, value.search_id)
        settings = limits.engine(session.prefs)
        # A separate bounded objective search, independent of the chosen personality.
        seconds = min(limits.max_ms / 1000, 1.2)
        depth = min(limits.max_depth, 15)
        try:
            def calculate(backend, budget):
                return inspect_move(backend, position, move, job.control, game.id,
                                    settings, budget, depth)

            rating = await pool.calculate(job, seconds, calculate)
            if (session.job is not job or session.game is not game
                    or game.revision != value.revision):
                raise HTTPException(409, "The game changed while rating this move.")
            return rating
        finally:
            if session.job is job:
                session.job = None

    @app.post("/api/games/{game_id}/engine")
    async def play_engine(request: Request, game_id: str, value: EngineRequest):
        session = session_for(request)
        game = game_for(session, game_id, value.revision)
        game.require_active()
        if game.board.turn == game.player:
            raise HTTPException(409, "It is your turn.")
        job = start_job(session, value.search_id)
        turn = game.board.turn

        def clock_budget():
            remaining = game.current_clock(time.monotonic())[turn]
            return max(0.001, min(remaining - 0.035, remaining * 0.45,
                                  remaining / 26 + game.increment * 0.70))

        try:
            move, report = await pool.run(game.board.copy(), session.prefs, job, game.id,
                                          clock_budget if game.clock is not None else None)
            if session.job is not job or session.game is not game or game.revision != value.revision:
                raise HTTPException(409, "Search cancelled.")
            if game.tick():
                return game.serialize()
            if move is None or not game.board.is_legal(move):
                raise HTTPException(503, "Gal did not return a legal move.")
            game.push(move.uci())
            game.analysis = report
            return game.serialize()
        finally:
            if session.job is job:
                session.job = None

    @app.post("/api/games/{game_id}/undo")
    async def undo(request: Request, game_id: str, value: Revision):
        session = session_for(request)
        game = game_for(session, game_id, value.revision)
        game.undo()
        session.cancel()
        return game.serialize()

    @app.post("/api/games/{game_id}/end")
    async def end(request: Request, game_id: str, value: End):
        session = session_for(request)
        game = game_for(session, game_id, value.revision)
        game.end(value.action)
        session.cancel()
        return game.serialize()

    @app.post("/api/positions")
    async def parse_position(request: Request, value: PositionInput):
        session_for(request)
        if (value.pgn is None) == (value.fen is None):
            raise HTTPException(422, "Enter one FEN or PGN.")
        if value.pgn is not None:
            board, headers = board_from_pgn(value.pgn)
        else:
            board, headers = board_from_fen(value.fen), {}
        return {**position_view(board), "pgn": export_pgn(board, headers)}

    @app.post("/api/analysis")
    async def analyze(request: Request, value: AnalysisInput):
        session = session_for(request)
        board = board_from_fen(value.fen)
        for uci in value.moves:
            push_legal(board, uci)
        job = start_job(session, value.search_id)
        try:
            _, report = await pool.run(board, session.prefs, job, object())
            if session.job is not job:
                raise HTTPException(409, "Search cancelled.")
            return report
        finally:
            if session.job is job:
                session.job = None

    @app.post("/api/reviews", status_code=202)
    async def start_review(request: Request, value: ReviewInput):
        session = session_for(request)
        if not value.moves:
            raise HTTPException(422, "Play or import at least one move to review a game.")
        board = board_from_fen(value.fen)
        for move in value.moves:
            push_legal(board, move)
        existing = session.review
        if existing and existing.board.root().fen() == board.root().fen() and existing.board.move_stack == board.move_stack:
            if existing.state in ("running", "complete"):
                return existing.serialize(include_position=True)
        if len(active_reviews) >= limits.workers:
            raise HTTPException(503, "A game review is already running. Try again when it finishes.")
        rate_use(session.recent_reviews, 3)
        result = value.result or board.result()
        review = Review(board, result)
        session.review = review
        task = asyncio.create_task(review.run(pool, session.prefs))
        active_reviews.add(task)

        def finished(work):
            active_reviews.discard(work)
            if not work.cancelled() and work.exception() is not None:
                review.state = "error"
                review.detail = "Game review could not complete."

        task.add_done_callback(finished)
        return review.serialize(include_position=True)

    @app.get("/api/reviews/current")
    async def current_review(request: Request):
        review = session_for(request).review
        return review.serialize(include_position=True) if review else None

    @app.get("/api/reviews/{review_id}")
    async def review_status(request: Request, review_id: str):
        review = session_for(request).review
        if review is None or review.id != review_id:
            raise HTTPException(404, "This game review expired.")
        return review.serialize()

    @app.post("/api/reviews/{review_id}/stop")
    async def stop_review(request: Request, review_id: str):
        review = session_for(request).review
        if review is None or review.id != review_id:
            raise HTTPException(404, "This game review expired.")
        review.stop()
        return review.serialize()

    @app.post("/api/cancel", status_code=204)
    async def cancel(request: Request, value: Cancel | None = None):
        session = session_for(request)
        if value is None or value.search_id is None:
            session.cancel()
        else:
            session.cancelled_ids.append(value.search_id)
            if session.job is not None and session.job.request_id == value.search_id:
                session.cancel()
        return Response(status_code=204)

    @app.get("/downloads/gal-cloud-alpha-0.2.zip")
    async def download():
        if not limits.release_file or not Path(limits.release_file).is_file():
            raise HTTPException(404)
        return FileResponse(limits.release_file, filename="gal-cloud-alpha-0.2.zip",
                            media_type="application/zip")

    if (limits.distribution / "index.html").is_file():
        for asset in ("assets", "pieces", "licenses"):
            if (limits.distribution / asset).is_dir():
                app.mount(f"/{asset}", StaticFiles(directory=limits.distribution / asset), name=asset)

        @app.get("/gal.svg", include_in_schema=False)
        async def logo():
            return FileResponse(limits.distribution / "gal.svg", media_type="image/svg+xml")

        @app.get("/", include_in_schema=False)
        @app.get("/play", include_in_schema=False)
        @app.get("/analysis", include_in_schema=False)
        @app.get("/settings", include_in_schema=False)
        @app.get("/review", include_in_schema=False)
        @app.get("/friends", include_in_schema=False)
        async def index():
            return FileResponse(limits.distribution / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
