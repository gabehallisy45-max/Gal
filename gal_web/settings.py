from dataclasses import dataclass
from pathlib import Path
import os

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from ace.config import Settings


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Preferences(Input):
    profile: Literal["Competitive", "Tal", "Extreme", "DK"] = "Tal"
    aggression: int = Field(100, ge=0, le=200)
    creativity: int = Field(100, ge=0, le=200)
    sacrifice: int = Field(100, ge=0, le=200)
    queen_sacrifice: int = Field(100, ge=0, le=200)
    max_loss: int = Field(-1, ge=-1, le=300)
    candidates: int = Field(6, ge=1, le=8)
    depth: int = Field(0, ge=0, le=32)
    time_ms: int = Field(1200, ge=100, le=10000)


def env_int(name, default, lower, upper):
    value = int(os.environ.get(name, default))
    if not lower <= value <= upper:
        raise ValueError(f"{name} must be between {lower} and {upper}")
    return value


@dataclass(frozen=True)
class Limits:
    workers: int = 1
    queue: int = 2
    max_ms: int = 1500
    max_depth: int = 18
    review_ms: int = 400
    threads: int = 1
    hash_mb: int = 24
    session_ttl: int = 1800
    sessions: int = 512
    searches_per_minute: int = 48
    stockfish: str = "<auto>"
    secure_cookie: bool = False
    origin: str = ""
    distribution: Path = Path(__file__).resolve().parents[1] / "web" / "dist"
    release_file: str = ""

    @classmethod
    def load(cls):
        return cls(
            workers=env_int("GAL_WORKERS", 1, 1, 8),
            queue=env_int("GAL_QUEUE", 2, 0, 16),
            max_ms=env_int("GAL_MAX_MS", 1500, 150, 10000),
            max_depth=env_int("GAL_MAX_DEPTH", 18, 4, 32),
            review_ms=env_int("GAL_REVIEW_MS", 400, 150, 1500),
            threads=env_int("GAL_THREADS", 1, 1, 8),
            hash_mb=env_int("GAL_HASH_MB", 24, 4, 512),
            session_ttl=env_int("GAL_SESSION_TTL", 1800, 60, 86400),
            sessions=env_int("GAL_MAX_SESSIONS", 512, 1, 4096),
            searches_per_minute=env_int("GAL_SEARCHES_PER_MINUTE", 48, 1, 120),
            stockfish=os.environ.get("STOCKFISH_PATH", "<auto>"),
            secure_cookie=os.environ.get("GAL_SECURE_COOKIE", "0") == "1",
            origin=os.environ.get("GAL_PUBLIC_ORIGIN", "").rstrip("/"),
            distribution=Path(os.environ.get("GAL_DIST", str(cls.distribution))),
            release_file=os.environ.get("GAL_RELEASE_FILE", ""),
        )

    def preferences(self, preferences):
        return preferences.model_copy(update={
            "time_ms": min(preferences.time_ms, self.max_ms),
            "depth": min(preferences.depth, self.max_depth),
        })

    def engine(self, preferences):
        values = preferences.model_dump(exclude={"depth", "time_ms"})
        return Settings(stockfish_path=self.stockfish, threads=self.threads, hash_mb=self.hash_mb,
                        debug=True, **values)
