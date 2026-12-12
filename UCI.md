# Gal — Alpha 0.2

A local UCI chess engine with a Tal-inspired move selector. An independently installed Stockfish calculates candidate moves. The selector can prefer a sound attack, a quiet threat, or a compensated sacrifice when the objective gap is small. Tal is the default profile.

## Windows setup

1. Install [Python 3.11 or newer](https://www.python.org/downloads/windows/) with the Python launcher.
2. Download [Stockfish](https://stockfishchess.org/download/) for your CPU and extract it to a permanent folder.
3. Extract this release, open Command Prompt in the project folder, and run:

   ```bat
   py -3 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   copy config.example.toml config.toml
   ```

4. Open `config.toml` and set the Stockfish executable's full path. For example:

   ```toml
   stockfish_path = 'C:\Tools\Stockfish\stockfish-windows-x86-64-avx2.exe'
   ```

   Replace the example path with your executable's actual name. With `stockfish_path = "<auto>"`, the engine checks `STOCKFISH_PATH`, then a project-local `stockfish.exe` or `stockfish`, then the system path. Linux also checks `/usr/games/stockfish`. Gameplay runs locally after setup.

## Launch and connect a GUI

In Command Prompt, run:

```bat
launch.cmd
```

The equivalent command is `.venv\Scripts\python.exe -u engine.py`. Enter these lines while the process is running. Wait for `bestmove` before entering `quit`.

```text
uci
isready
position startpos moves e2e4
go depth 12
```

In your chess GUI, add a **UCI** engine. If the GUI accepts batch files, select `launch.cmd`. If it exposes a command and arguments, select the project's full `.venv\Scripts\python.exe` path and pass `-u` plus the full path to `engine.py` as arguments. Set the working directory to the extracted project folder if the GUI asks for one. Configure the backend path in `config.toml` or in the GUI's **Stockfish Path** engine option. The board and moves stay in your chess GUI.

## Profile settings

| Profile | Maximum normal loss | Near-equal band | Style |
|---|---:|---:|---|
| Competitive | 15 cp | 10 cp | Moderate |
| Tal | 45 cp | 20 cp | High, with a stronger queen-sacrifice preference |
| Extreme | 90 cp | 35 cp | Highest preference for dynamic play |

Set **Profile** in the GUI or enter `setoption name Profile value Competitive`. **Aggression**, **Creativity Preference**, **Sacrifice Preference**, and **Queen Sacrifice Preference** have a neutral multiplier of 100. **Max Evaluation Loss** uses `-1` for the profile default and `0` to require equal centipawn evaluations. **Candidate Count**, **Threads**, and **Hash** (MiB) control search cost. **Debug** adds candidate details and selection explanations as UCI `info string` lines.

## How the selector works

Stockfish normally evaluates up to six MultiPV lines. Short time or node budgets reduce that count. The selector compares exact scores from a completed search depth, using newer information conservatively. Objective filters protect evaluations around equality and clear advantages, preserve the fastest detected winning mate, reject moves that allow avoidable mate, and tighten the tolerance in defensive positions.

The engine then measures changes in enemy king pressure, credible threats, tactical patterns, activity, passed-pawn prospects, and forcing moves in the principal variation. It discounts overlapping signals. The sacrifice evaluator follows material balances through the variation and checks for sustained pressure, later material recovery, passed pawns, or other measured compensation. When the shared budget permits, the engine samples several defensive replies to promising alternatives and can reject a sacrifice if the recheck turns up a stronger defense. UCI score and PV fields come from Stockfish. Debug reports the personality score and verification status separately.

## Tests and benchmark

From the project folder:

```bat
.venv\Scripts\python.exe run_tests.py
.venv\Scripts\python.exe benchmark.py --out benchmark-local.json
```

To run the live integration tests, set `STOCKFISH_PATH` to your executable or make it discoverable on `PATH`. The benchmark also accepts `--stockfish "C:\path\to\stockfish.exe"`. Linux and macOS can use a Python 3.11+ virtual environment and run `python engine.py`, `python run_tests.py`, and `python benchmark.py` from it.

`benchmark_positions.json` contains 40 valid positions. Optional motif moves identify legal examples and are independent of the benchmark's choice of best move. Each mode receives the same nominal limit of 160,000 nodes. An independent Stockfish pass with 420,000 nodes analyzes the moves chosen by the four modes together. Loss is the positive difference from the ordinary Stockfish choice on that comparison pass. Mate results are counted separately. `benchmark_results.json` contains the aggregate and per-position results. See `ENGINE-BENCHMARK.md` for the measured results and environment.

## Limits

- MultiPV and defense sampling trade calculation depth for breadth. Short searches, unstable scores, and incomplete candidate groups favor the objective move. Depth-only searches use the primary PV for tactical evidence.
- Budgets are shared using the last node count Stockfish reports. Stockfish may overshoot a UCI node limit at polling boundaries. Wall-clock latency also includes child startup, operating-system scheduling, and stop handling. Call `isready` before a timed game so the backend can warm up.
- The tactical patterns, compensation model, and sampled defensive replies are heuristics. Candidate coverage limits which quiet attacks and sacrifices can be discovered, and the engine can miss tactical motifs beyond the analyzed lines.
- Standard chess is supported. Chess960, GUI pondering, and permanent opening books are outside this release.
- Stockfish is separately distributed under [GPL-3.0](https://github.com/official-stockfish/Stockfish/blob/master/Copying.txt). The [python-chess dependency](https://github.com/niklasf/python-chess) is also separately installed. The ZIP contains neither dependency.

## Engine follow-up

Add deeper reference evaluations for selected quiet and queen-sacrifice positions, validate GUI setup on Windows, and measure clock and match performance across several game lengths. Refine the compensation and defensive-reply heuristics using the positions where the profiles diverge most.
