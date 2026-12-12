from threading import Event, Lock, Timer

import chess.engine

from .candidates import CandidateCollector
from .config import find_stockfish


class SearchControl:
    def __init__(self):
        self.stopped = Event()
        self.lock = Lock()
        self.active = None

    def attach(self, stop, abort):
        with self.lock:
            self.active = (stop, abort, None)
            if self.stopped.is_set():
                self._interrupt()

    def _interrupt(self):
        if self.active is None or self.active[2] is not None:
            return
        stop, abort, _ = self.active
        kill = Timer(0.60, abort)
        kill.daemon = True
        self.active = (stop, abort, kill)
        kill.start()
        stop()

    def cancel(self):
        self.stopped.set()
        with self.lock:
            self._interrupt()

    def detach(self):
        with self.lock:
            if self.active and self.active[2]:
                self.active[2].cancel()
            self.active = None


class Stockfish:
    def __init__(self):
        self.engine = None
        self.path = None
        self.configuration = None

    def close(self, *, graceful=False):
        engine, self.engine = self.engine, None
        if engine is None:
            return
        if graceful and not engine.returncode.done():
            try:
                engine.quit()
                return
            except (chess.engine.EngineError, TimeoutError, OSError):
                pass
        engine.close()

    def ready(self, settings):
        path = find_stockfish(settings.stockfish_path)
        if self.engine is None or self.path != path or self.engine.returncode.done():
            self.close()
            self.engine = chess.engine.SimpleEngine.popen_uci(
                [path], timeout=3.0, setpgrp=True,
            )
            self.path = path
            self.configuration = None
        configuration = {"Threads": settings.threads, "Hash": settings.hash_mb}
        if configuration != self.configuration:
            self.engine.configure(configuration)
            self.configuration = configuration
        return self.engine

    def analyse(self, board, limit, count, control, game, *, root_moves=None,
                timeout=None, progress=None, reserve_check=None):
        engine = self.engine
        legal = list(board.legal_moves) if root_moves is None else root_moves
        collector = CandidateCollector(board, legal, count)
        # movetime alone cannot protect against a hung subprocess.
        watchdog = None
        if timeout is not None:
            watchdog = Timer(max(0.001, timeout), control.cancel)
            watchdog.daemon = True
            watchdog.start()
        try:
            with engine.analysis(board, limit, multipv=count, root_moves=root_moves,
                                 info=chess.engine.INFO_ALL, game=game) as result:
                control.attach(result.stop, engine.close)
                for info in result:
                    previous = collector.leader
                    previous_group = collector.complete
                    collector.record(info)
                    if (reserve_check and collector.complete is not previous_group
                            and reserve_check(collector.complete, collector.nodes)):
                        result.stop()
                        reserve_check = None
                    if progress and collector.leader is not previous:
                        progress(collector.leader, collector.nodes)
                return collector.finish(result.wait().move)
        except (chess.engine.EngineError, TimeoutError, OSError) as exc:
            # A cancellation may still have yielded complete iterations.
            exc.partial = collector.finish(None)
            raise
        finally:
            control.detach()
            if watchdog is not None:
                watchdog.cancel()
