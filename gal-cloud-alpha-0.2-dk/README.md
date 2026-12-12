# GAL Cloud — Alpha 0.2

Gal is a web chess engine with four selectable profiles: Competitive, Tal, Extreme, and DK. The product focuses on playing against Gal, position analysis, game review, and engine settings. An optional Friends mode allows private, untimed chess via a single-use invitation. Public matchmaking, chat, and accounts are not provided. The React board and FastAPI service share one origin. Python-chess holds authoritative positions, histories, and clocks. The original Gal move selector ranks Stockfish MultiPV candidates within its objective safeguards. The analysis panel reports Gal’s actual search data and diagnostics. Scores are shown from White’s perspective.

## Play a friend

Open **Friends**, create a private game, and send the invite link to the person you want to play. The creator plays White and the invited player plays Black. Moves are validated on the server. The game is untimed; the browser tab can reconnect after refresh. Rooms expire after two hours of inactivity or server restart. No accounts, public room list, or chat are required.

## Copy a game and review moves

Select **Copy PGN**, open [Chess.com Analysis](https://www.chess.com/analysis), and paste under **Load PGN**. The copied text is standard PGN with SAN moves, a game result, and the starting FEN when needed. Chess.com receives the text only when you paste it.

Select **Review game** in Play or Analysis, or load a PGN in the **Review** tab. Review shows one rating per half-move, both sides’ rating totals, the played and recommended evaluations, and the recommended continuation. Select a rated move in the history to inspect it. When Stockfish recommends a different move, **Show engine move** displays it on the board.

| Chess.com term | GAL term |
|---|---|
| Brilliant | Genius |
| Great | Amazing |
| Best | Top |
| Excellent | Superb |
| Good | Solid |
| Book | Theory |
| Forced | Only Move |
| Inaccuracy | Imprecise |
| Mistake | Error |
| Miss | Overlooked |
| Blunder | Horrible |

GAL applies its own rating rules to bounded Stockfish searches. It compares the played and recommended moves from the same search when possible and rechecks both together if the played move falls outside the initial candidates. Ratings consider centipawn loss, forced mates, and missed wins. Genius also requires evidence of compensation for a sacrifice. Theory uses the CC0 Lichess opening references in `gal_web/data/`. When the search lacks comparable lines, GAL shows **Unrated**.

## Quick start with Docker

```sh
docker build -t gal-cloud:alpha-0.2 .
docker run --rm --env-file .env.example -p 8080:8080 gal-cloud:alpha-0.2
```

Open `http://localhost:8080/`. The image installs a compatible Linux Stockfish from Debian and includes the compiled frontend. The health endpoint is `/api/health`. It returns HTTP 200 when the engine is ready. The default entry point runs one Uvicorn worker as a non-root user. The container honors `PORT`.

If your build network uses an enterprise TLS inspection proxy, pass its trusted CA bundle as a BuildKit secret. The same Dockerfile accepts the optional secret without storing it in the image.

```sh
docker build --secret id=proxy_ca,src=/path/to/ca-bundle.pem -t gal-cloud:alpha-0.2 .
```

## Local development

Use Python 3.11 or later, Node.js 22 or later, and a compatible [Stockfish executable](https://stockfishchess.org/download/). Point `STOCKFISH_PATH` to the executable if it is outside the system path. Run these commands from the repository root on macOS or Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
export STOCKFISH_PATH=/full/path/to/stockfish
python -m uvicorn gal_web.server:app --host 127.0.0.1 --port 8009 --reload
```

In a separate terminal:

```sh
cd web
npm ci
npm run dev
```

Open `http://localhost:5173/`. Vite proxies relative `/api` requests to the local service. For a native production build:

```sh
cd web && npm ci && npm run build && cd ..
python -m uvicorn gal_web.server:app --host 0.0.0.0 --port 8080 --workers 1
```

Use [UCI.md](UCI.md) for the Windows UCI launcher and stand-alone engine. [ENGINE-BENCHMARK.md](ENGINE-BENCHMARK.md) records the original Alpha 0.1 engine benchmark.

## Public hosting

1. Upload this repository to your authorized source host and create a Docker web service on your chosen container platform. Set the Dockerfile path to `Dockerfile`; use its default startup command.
2. Use one service instance, one Uvicorn worker, and at least **1 vCPU and 512 MiB RAM** as a starting size. Use the platform-assigned `PORT`. Set the readiness check to `/api/health`.
3. Enable HTTPS at the provider. Set `GAL_SECURE_COOKIE=1` and `GAL_PUBLIC_ORIGIN=https://your-actual-hostname`. If the platform terminates HTTPS through a trusted reverse proxy, configure Uvicorn’s `FORWARDED_ALLOW_IPS` with the provider’s trusted ingress addresses where applicable. The frontend calls its own origin.
4. Deploy and verify the issued URL from a new browser session. Confirm `/api/health` returns 200, play one move and receive Gal’s response, and load a FEN under Analysis.

No hosting account or paid project is created by this repository. A private development preview can be served directly from the current environment.

## Server limits and behavior

| Variable | Default | Meaning |
|---|---:|---|
| `GAL_WORKERS` | 1 | Concurrent Stockfish processes |
| `GAL_QUEUE` | 2 | Waiting searches before returning busy |
| `GAL_MAX_MS` | 1500 | Search calculation ceiling in milliseconds |
| `GAL_MAX_DEPTH` | 18 | Depth ceiling in auto and fixed-depth modes |
| `GAL_REVIEW_MS` | 400 | Total search time budget per half-move in game review |
| `GAL_THREADS` | 1 | Stockfish threads per process |
| `GAL_HASH_MB` | 24 | Stockfish hash per process |
| `GAL_SEARCHES_PER_MINUTE` | 48 | Per-session search rate limit |
| `GAL_SESSION_TTL` | 1800 | Inactive session lifetime in seconds |
| `GAL_MAX_SESSIONS` | 512 | Maximum live anonymous sessions |

Queued searches wait at most 800 ms for a worker. Each visitor has at most one active search. A hard request deadline cancels the child search if it fails to stop within its calculation window. HTTP request bodies are capped at 64 KiB. Requests can return 429 when rate-limited or 503 when the engine is unavailable or the pool is busy. Engine thread and hash settings come from the server environment.

Games use anonymous, isolated sessions stored in server memory. Games expire after inactivity or when the process restarts. Browser settings survive a reconnect where local storage is available. Timed games keep running while the user navigates or disconnects. Analysis is on demand. PGN import loads one game’s main line, and this alpha supports standard chess only. Evaluation data may be unavailable for terminal, forced-move, incomplete, or interrupted searches. The panel identifies the position before Gal’s last move when displaying that decision.

## Verify

```sh
python run_tests.py
cd web
npm run build
npx playwright install chromium
GAL_TEST_URL=http://127.0.0.1:8080 npm test
```

The browser suite expects a production build served by FastAPI and a working Stockfish backend. `GAL_CHROMIUM` can select an installed Chromium executable.

## Attribution

Gal is independent of Stockfish. Stockfish is GPL-3.0, and the production image installs the Debian package with its license notices. The matching source is available from [Debian](https://sources.debian.org/src/stockfish/) and [upstream](https://github.com/official-stockfish/Stockfish). The image retains the packaged Stockfish copyright file at `/usr/share/doc/stockfish/copyright`. If you distribute an image, provide corresponding source for the exact Stockfish package you distribute under the applicable GPL terms. Python-chess is a separately installed GPL-3.0 dependency. Frontend dependency notices are in `web/public/licenses/`.

Cburnett SVG chess pieces by Colin M. L. Burnett are distributed unmodified under GPL-2.0-or-later. The source, attribution, and license text are in `web/public/pieces/`.


## Engine profiles
Tal is the flagship aggressive profile with the highest attack, creativity, and sacrifice weights and a tighter evaluation loss ceiling than Extreme. Its relative playing strength has not yet been benchmarked. DK compares all legal moves and selects an inaccuracy or worse whenever the search establishes one. On eligible turns it has a 50% chance to choose a verified negatively rated queen blunder; otherwise it selects the weakest negatively rated move. Forced moves, equivalent positions, incomplete searches and later deeper reviews may prevent a guaranteed negative label. DK does not invent evaluations for unsearched moves. The Play screen includes a quick engine mode selector and first/back/forward/latest history controls.

### Live move ratings
Toggle **Live move ratings** on Play. Each human move is independently compared against objective Stockfish lines before Gal replies; the existing game-review classifier provides the rating. The label appears below the board and in move history, with a colored destination-square marker when that move is displayed. The extra search is bounded and optional; clocks continue in timed games, and a busy or failed rating never prevents subsequent play. Ratings are estimates and may differ from a later full-game review.

### Appearance update
Settings → Board and pieces: select any of 16 board palettes or 7 piece sets. All original sets use consistent 48×48 vector canvases. Classic retains its prior license and receives optical sizing adjustments. Appearance saves locally. Chess.com proprietary artwork is not included. Added 11 timed presets plus untimed. Superb is displayed as Consummate; its internal grade key is unchanged.

### Board and sound refresh
Standard now uses full-square traditional two-tone vector pieces with consistent optical baselines. Green is the default board; the prior palettes and piece selections remain available. The Play toolbar includes an optional, locally saved sound switch. Move, capture, check and checkmate cues are distinct original synthesized sounds, played once for newly accepted moves by either side (mate takes priority over check, then capture). History navigation and undo are silent. The browser must receive a user interaction before playing sound. The tagline has been removed from the header and tab title.
