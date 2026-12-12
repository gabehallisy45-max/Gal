import asyncio
from dataclasses import replace
from threading import Event
import time
import unittest
from unittest.mock import patch

import chess
from fastapi.testclient import TestClient
import httpx

from ace.config import find_stockfish
from ace.selection import Decision
from gal_web.game import Game
from gal_web.pool import score_view
from gal_web.server import create_app
from gal_web.settings import Limits


def stockfish():
    try:
        return find_stockfish("<auto>")
    except FileNotFoundError:
        return None


LIVE = stockfish()
LIMITS = Limits(stockfish=LIVE or "/missing/stockfish", max_ms=400, max_depth=12)
OPERA_FEN = "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"


def setup(client):
    return client.get("/api/config").json()


class GameTests(unittest.TestCase):
    def test_increment_timeout_and_undo(self):
        game = Game(chess.Board(), chess.WHITE, "15+10")
        game.running_since -= 2
        game.push("e2e4")
        self.assertAlmostEqual(game.clock[chess.WHITE], 908, places=0)
        game.running_since -= 3
        game.push("e7e5")
        self.assertAlmostEqual(game.clock[chess.BLACK], 907, places=0)
        game.undo()
        self.assertEqual(game.board.fen(), chess.Board().fen())
        self.assertEqual(game.clock[chess.WHITE], 900)
        game.running_since -= 901
        self.assertTrue(game.tick())
        self.assertEqual(game.result, "0-1")

    def test_checkmate_stalemate_and_score_perspective(self):
        mate = Game(chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"), chess.WHITE, "untimed")
        draw = Game(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), chess.WHITE, "untimed")
        self.assertEqual(mate.result, "1-0")
        self.assertEqual(draw.result, "1/2-1/2")
        self.assertEqual(score_view(chess.engine.Cp(55), chess.BLACK), {"cp": -55, "mate": None})
        self.assertEqual(score_view(chess.engine.Mate(2), chess.BLACK), {"cp": None, "mate": -2})


class WebTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(LIMITS)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.settings = setup(self.client)

    def test_health_sessions_and_configuration_validation(self):
        with TestClient(create_app(replace(LIMITS, stockfish="/missing/engine"))) as unavailable:
            self.assertEqual(unavailable.get("/api/health").status_code, 503)
            self.assertNotIn("missing", unavailable.get("/api/health").text)
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200 if LIVE else 503)
        self.assertEqual(health.json()["engine"], "Gal")
        prefs = {**self.settings["preferences"], "profile": "Extreme", "time_ms": 9000, "depth": 25}
        result = self.client.put("/api/config", json=prefs)
        self.assertEqual(result.json()["time_ms"], 400)
        self.assertEqual(result.json()["depth"], 12)
        self.assertEqual(result.json()["profile"], "Extreme")
        self.assertEqual(self.client.put("/api/config", json={**prefs, "threads": 99}).status_code, 422)
        self.assertEqual(self.client.put("/api/config", json={**prefs, "aggression": 900}).status_code, 422)

    def test_game_legal_move_and_session_isolation(self):
        result = self.client.post("/api/games", json={"preset": "5+0"})
        self.assertEqual(result.status_code, 201)
        game = result.json()
        path = "/api/games/" + game["id"]
        self.assertEqual(self.client.post(path + "/moves", json={"uci": "e2e6", "revision": 0}).status_code, 422)
        move = self.client.post(path + "/moves", json={"uci": "e2e4", "revision": 0}).json()
        self.assertEqual(move["history"][0]["san"], "e4")
        self.assertLess(move["clock"]["white"], 300001)
        self.assertEqual(self.client.post(path + "/moves", json={"uci": "e7e5", "revision": 0}).status_code, 409)
        self.assertEqual(self.client.post(path + "/moves", json={"uci": "e7e5", "revision": 1}).status_code, 409)
        with TestClient(self.app) as other:
            setup(other)
            self.assertEqual(other.get(path).status_code, 404)
            self.assertEqual(other.post(path + "/moves", json={"uci": "e7e5", "revision": 1}).status_code, 404)
        undone = self.client.post(path + "/undo", json={"revision": 1}).json()
        self.assertEqual(undone["history"], [])
        resigned = self.client.post(path + "/end", json={"revision": 2, "action": "resign"}).json()
        self.assertEqual(resigned["result"], "0-1")

    def test_fen_pgn_and_http_boundaries(self):
        self.assertEqual(self.client.post("/api/positions", json={"fen": "invalid"}).status_code, 422)
        self.assertEqual(self.client.post("/api/positions", json={"pgn": "1. e9 e5"}).status_code, 422)
        loaded = self.client.post("/api/positions", json={"pgn": "1. e4 (1. d4) e5 2. Nf3 Nc6 *"})
        self.assertEqual([ply["san"] for ply in loaded.json()["history"]], ["e4", "e5", "Nf3", "Nc6"])
        self.assertEqual(self.client.post("/api/analysis", json={"moves": ["0000"]}).status_code, 422)
        self.assertEqual(self.client.post("/api/games", json={}, headers={"Origin": "https://unrelated.example"}).status_code, 403)
        self.assertEqual(self.client.post("/api/games", content=" " * 66000).status_code, 413)
        self.assertIn("frame-ancestors 'self'", self.client.get("/api/config").headers["content-security-policy"])
        self.assertEqual(self.client.get("/api/config").headers["cache-control"], "no-store")

    @unittest.skipUnless(LIVE, "Set STOCKFISH_PATH for live searches")
    def test_live_play_and_analysis(self):
        game = self.client.post("/api/games", json={"color": "black"}).json()
        path = "/api/games/" + game["id"]
        result = self.client.post(path + "/engine", json={"revision": 0})
        self.assertEqual(result.status_code, 200, result.text)
        game = result.json()
        self.assertEqual(game["history"][0]["color"], "white")
        stats = game["last_analysis"]
        self.assertGreater(stats["nodes"], 0)
        self.assertGreater(stats["selected"]["depth"], 0)
        self.assertTrue(stats["selected"]["pv"])
        self.assertEqual(self.client.post(path + "/engine", json={"revision": 0}).status_code, 409)
        prefs = {**self.settings["preferences"], "profile": "Extreme"}
        self.client.put("/api/config", json=prefs)
        result = self.client.post("/api/analysis", json={"fen": OPERA_FEN})
        report = result.json()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(report["profile"], "Extreme")
        self.assertEqual(report["selected_san"], "Qb8+")
        self.assertEqual(report["selected"]["score"], {"cp": None, "mate": 2})


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancellation_replacement_and_capacity(self):
        entered = Event()

        def slow(_backend, board, _settings, _, control, __, **_kwargs):
            entered.set()
            control.stopped.wait(1.8)
            return Decision(next(iter(board.legal_moves)))

        app = create_app(replace(LIMITS, workers=1, queue=0))
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as a, \
                       httpx.AsyncClient(transport=transport, base_url="http://test") as b:
                await a.get("/api/config")
                await b.get("/api/config")
                old = (await a.post("/api/games", json={"color": "black"})).json()
                with patch("gal_web.pool.choose", slow):
                    thinking = asyncio.create_task(a.post(f"/api/games/{old['id']}/engine", json={"revision": 0}))
                    self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                    self.assertEqual((await b.post("/api/analysis", json={})).status_code, 503)
                    current = (await a.post("/api/games", json={"color": "white"})).json()
                    self.assertEqual((await thinking).status_code, 409)
                    self.assertEqual((await a.get(f"/api/games/{old['id']}")).status_code, 404)
                    self.assertEqual((await a.get(f"/api/games/{current['id']}")).json()["history"], [])
                    await asyncio.sleep(.05)
                    entered.clear()
                    await a.post("/api/cancel", json={"search_id": "before-start"})
                    self.assertEqual((await a.post("/api/analysis", json={"search_id": "before-start"})).status_code, 409)
                    pending = asyncio.create_task(a.post("/api/analysis", json={"search_id": "current-search"}))
                    self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                    self.assertEqual((await a.post("/api/cancel", json={"search_id": "older-search"})).status_code, 204)
                    self.assertFalse(pending.done())
                    self.assertEqual((await a.post("/api/cancel", json={"search_id": "current-search"})).status_code, 204)
                    self.assertEqual((await pending).status_code, 409)

    async def test_timeout_then_rate_limit(self):
        def idle(_backend, board, _settings, _, control, __, **_kwargs):
            control.stopped.wait(2)
            return Decision(next(iter(board.legal_moves)))

        app = create_app(replace(LIMITS, max_ms=150, searches_per_minute=1))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                await client.get("/api/config")
                with patch("gal_web.pool.choose", idle):
                    started = time.monotonic()
                    timed_out = await client.post("/api/analysis", json={})
                    self.assertEqual(timed_out.status_code, 504)
                    self.assertLess(time.monotonic() - started, 1.6)
                    self.assertEqual((await client.post("/api/analysis", json={})).status_code, 429)
