from dataclasses import dataclass, replace
import os
from pathlib import Path
import shutil
import tomllib


@dataclass(frozen=True)
class Profile:
    loss: int
    near: int
    aggression: float
    creativity: float
    sacrifice: float
    queen: float


PROFILES = {
    "Competitive": Profile(15, 10, 0.62, 0.65, 0.65, 0.70),
    "Tal": Profile(45, 20, 1.00, 1.00, 1.00, 1.45),
    "Extreme": Profile(90, 35, 1.38, 1.35, 1.40, 1.55),
    "DK": Profile(0, 0, 0, 0, 0, 0),
}


@dataclass(frozen=True)
class Settings:
    stockfish_path: str = "<auto>"
    threads: int = 1
    hash_mb: int = 32
    profile: str = "Tal"
    aggression: int = 100
    max_loss: int = -1
    candidates: int = 6
    sacrifice: int = 100
    queen_sacrifice: int = 100
    creativity: int = 100
    debug: bool = False

    @property
    def style(self):
        profile = PROFILES[self.profile]
        return Profile(
            profile.loss if self.max_loss == -1 else self.max_loss,
            profile.near,
            profile.aggression * self.aggression / 100,
            profile.creativity * self.creativity / 100,
            profile.sacrifice * self.sacrifice / 100,
            profile.queen * self.queen_sacrifice / 100,
        )


# Public option name, Settings field, UCI type, and allowed limits.
OPTIONS = (
    ("Stockfish Path", "stockfish_path", "string", ()),
    ("Threads", "threads", "spin", (1, 64)),
    ("Hash", "hash_mb", "spin", (1, 4096)),
    ("Profile", "profile", "combo", tuple(PROFILES)),
    ("Aggression", "aggression", "spin", (0, 200)),
    ("Max Evaluation Loss", "max_loss", "spin", (-1, 300)),
    ("Candidate Count", "candidates", "spin", (1, 12)),
    ("Sacrifice Preference", "sacrifice", "spin", (0, 200)),
    ("Queen Sacrifice Preference", "queen_sacrifice", "spin", (0, 200)),
    ("Creativity Preference", "creativity", "spin", (0, 200)),
    ("Debug", "debug", "check", ()),
)


def option_lines(settings):
    for name, field, kind, limits in OPTIONS:
        default = getattr(settings, field)
        if kind == "check":
            default = str(default).lower()
        elif kind == "string":
            default = " ".join(str(default).splitlines()) or "<auto>"
        suffix = ""
        if kind == "spin":
            suffix = f" min {limits[0]} max {limits[1]}"
        elif kind == "combo":
            suffix = "".join(f" var {value}" for value in limits)
        yield f"option name {name} type {kind} default {default}{suffix}"


def set_option(settings, name, value, *, config=False):
    for public, field, kind, limits in OPTIONS:
        if (field if config else public).casefold() != name.casefold():
            continue
        value = str(value).strip()
        if kind == "spin":
            value = int(value)
            if not limits[0] <= value <= limits[1]:
                raise ValueError(f"{public} must be between {limits[0]} and {limits[1]}")
        elif kind == "check":
            if value.lower() not in ("true", "false"):
                raise ValueError(f"{public} expects true or false")
            value = value.lower() == "true"
        elif kind == "combo":
            matches = [item for item in limits if item.casefold() == value.casefold()]
            if not matches:
                raise ValueError(f"{public} expects one of {', '.join(limits)}")
            value = matches[0]
        else:
            value = value.strip('"') or "<auto>"
        return replace(settings, **{field: value})
    raise ValueError(f"unknown option {name}")


def load_settings(filename):
    settings = Settings()
    if filename.is_file():
        with filename.open("rb") as stream:
            values = tomllib.load(stream)
        for name, value in values.items():
            settings = set_option(settings, name, value, config=True)
        path = Path(settings.stockfish_path).expanduser()
        if settings.stockfish_path != "<auto>" and not path.is_absolute():
            # Executable names on PATH still work when no file exists beside the config.
            local = filename.resolve().parent / path
            if local.is_file() or path.parent != Path("."):
                settings = replace(settings, stockfish_path=str(local))
    return settings


def find_stockfish(configured):
    if configured != "<auto>":
        choices = [configured]
    elif os.environ.get("STOCKFISH_PATH"):
        choices = [os.environ["STOCKFISH_PATH"]]
    else:
        project = Path(__file__).resolve().parents[1]
        choices = [str(project / "stockfish.exe"), str(project / "stockfish"),
                   "stockfish", "/usr/games/stockfish"]
    for name in choices:
        path = Path(os.path.expandvars(name)).expanduser()
        if path.is_file():
            return str(path.resolve())
        located = shutil.which(str(path))
        if located:
            return str(Path(located).resolve())
    raise FileNotFoundError("Stockfish executable not found; configure Stockfish Path or STOCKFISH_PATH")
