import asyncio
from dataclasses import dataclass, field
import logging
import time

import chess
from fastapi import HTTPException

from ace.backend import SearchControl, Stockfish
from ace.budget import Budget
from ace.search import BACKEND_ERRORS, choose
from .position import color_name
from .settings import Preferences


log = logging.getLogger(__name__)


@dataclass(eq=False)
class Job:
    request_id: str | None = None
    control: SearchControl = field(default_factory=SearchControl)
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)

    def cancel(self):
        self.control.cancel()
        self.cancelled.set()


def score_view(score, turn):
    white = score if turn else -score
    return {"cp": white.score(), "mate": white.mate()}


def line_view(board, candidate):
    if candidate is None:
        return None
    cursor = board.copy(stack=False)
    pv = []
    for move in candidate.pv[:18]:
        if not cursor.is_legal(move):
            break
        pv.append(cursor.san(move))
        cursor.push(move)
    return {"move": candidate.move.uci(), "san": board.san(candidate.move),
            "score": score_view(candidate.score, board.turn), "depth": candidate.depth, "pv": pv}


def decision_view(board, decision, preferences, elapsed):
    entries = []
    for item in decision.evaluations:
        entries.append({
            **line_view(board, item.candidate), "loss_cp": item.loss,
            "personality": round(item.personality, 2),
            "sacrifice": item.features.sacrifice.kind,
            "verification": item.verification.status,
            "verification_score": score_view(item.verification.score, board.turn)
                                  if item.verification.score is not None else None,
            "eligible": not item.rejection, "rejection": item.rejection,
            "reasons": list(dict.fromkeys((*item.features.sacrifice.reasons, *item.features.labels))),
        })
    chosen = decision.candidate
    loss = next((item.loss for item in decision.evaluations if item.candidate.move == decision.move),
                0 if decision.best and decision.best.move == decision.move else None)
    return {
        "root_fen": board.fen(en_passant="fen"), "turn": color_name(board.turn),
        "reason": decision.reason, "profile": preferences.profile,
        "selected_san": board.san(decision.move) if decision.move else None,
        "selected": line_view(board, chosen), "objective": line_view(board, decision.best),
        "loss_cp": loss, "candidates": entries, "time_ms": round(elapsed * 1000),
        "nodes": decision.nodes or None,
        "nps": round(decision.nodes / elapsed) if decision.nodes and elapsed else None,
    }


class Pool:
    def __init__(self, limits):
        self.limits = limits
        self.backends = [Stockfish() for _ in range(limits.workers)]
        self.free = asyncio.Queue(maxsize=limits.workers)
        for backend in self.backends:
            self.free.put_nowait(backend)
        self.active = {}
        self.waiters = 0
        self.ready = False
        self.running = True

    async def start(self):
        prefs = self.limits.engine(Preferences())

        def warm(backend):
            try:
                backend.ready(prefs).ping()
                return True
            except BACKEND_ERRORS:
                backend.close()
                return False

        self.ready = any(await asyncio.gather(*(asyncio.to_thread(warm, backend)
                                               for backend in self.backends)))

    async def acquire(self, job):
        if job.cancelled.is_set() or not self.running:
            raise HTTPException(409, "Search cancelled.")
        if not self.free.empty():
            return self.free.get_nowait()
        if self.waiters >= self.limits.queue:
            raise HTTPException(503, "Gal is busy. Try again in a moment.")
        self.waiters += 1
        get = asyncio.create_task(self.free.get())
        cancel = asyncio.create_task(job.cancelled.wait())
        try:
            done, _ = await asyncio.wait({get, cancel}, timeout=0.8,
                                         return_when=asyncio.FIRST_COMPLETED)
            if get in done and not job.cancelled.is_set():
                return get.result()
            if get in done and not get.cancelled():
                self.free.put_nowait(get.result())
            if job.cancelled.is_set():
                raise HTTPException(409, "Search cancelled.")
            raise HTTPException(503, "Gal is busy. Try again in a moment.")
        finally:
            if not get.done():
                get.cancel()
            cancel.cancel()
            self.waiters -= 1

    async def run(self, board, preferences, job, game_key, clock_seconds=None):
        preferences = self.limits.preferences(preferences)
        seconds = preferences.time_ms / 1000
        settings = self.limits.engine(preferences)
        depth = preferences.depth or self.limits.max_depth

        def calculate(backend, seconds):
            started = time.monotonic()
            errors = []
            # An explicit depth requests completion at that depth within the time ceiling.
            # Automatic depth uses the same ceiling but permits the normal adaptive recheck.
            budget = Budget(depth=preferences.depth or None, seconds=seconds,
                            threads=settings.threads, depth_ceiling=depth)
            decision = choose(backend, board, settings, budget, job.control, game_key, error=errors.append)
            if errors:
                raise RuntimeError("Engine search failed")
            if decision.reason.startswith("DK incomplete:"):
                raise TimeoutError("DK needs a complete all-move search")
            if job.control.stopped.is_set() and decision.candidate is None:
                raise TimeoutError("Engine did not complete a search")
            view = decision_view(board, decision, preferences, time.monotonic() - started)
            return decision.move, view

        return await self.calculate(job, seconds, calculate, clock_seconds)

    async def calculate(self, job, seconds, operation, clock_seconds=None):
        backend = await self.acquire(job)
        if clock_seconds is not None:
            seconds = min(seconds, max(0.001, clock_seconds()))
        future = asyncio.create_task(asyncio.to_thread(operation, backend, seconds))
        self.active[future] = job

        def done(task):
            self.active.pop(task, None)
            if not task.cancelled():
                task.exception()
            if self.running:
                self.free.put_nowait(backend)

        future.add_done_callback(done)
        cancelled = asyncio.create_task(job.cancelled.wait())
        try:
            complete, _ = await asyncio.wait({future, cancelled}, timeout=seconds + 0.95,
                                              return_when=asyncio.FIRST_COMPLETED)
            if cancelled in complete or job.cancelled.is_set():
                raise HTTPException(409, "Search cancelled.")
            if future not in complete:
                job.cancel()
                raise HTTPException(504, "Gal’s search timed out. Try again.")
            try:
                result = future.result()
            except TimeoutError:
                raise HTTPException(504, "Gal’s search timed out. Try again.") from None
            except Exception:
                self.ready = False
                log.warning("Gal engine calculation failed")
                raise HTTPException(503, "The calculation engine is unavailable.") from None
            self.ready = True
            return result
        except asyncio.CancelledError:
            job.cancel()
            raise
        finally:
            cancelled.cancel()

    async def close(self):
        self.running = False
        for job in self.active.values():
            job.cancel()
        if self.active:
            await asyncio.wait(tuple(self.active), timeout=1.5)
        await asyncio.gather(*(asyncio.to_thread(backend.close) for backend in self.backends))
