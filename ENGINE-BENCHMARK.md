# Alpha 0.1 verification

## Tests

All 23 automated tests passed on Linux x86-64 with Python 3.12.14 and Stockfish 17.1. This includes live UCI searches with depth, node, movetime, and clock limits, cancellation, repeated searches, and the Morphy Opera Game mate in two. Other tests cover legal special moves, side-to-move evaluations, repetitions, checkmate, stalemate, an automatically drawn position with legal moves, defensive safeguards, a backend crash, a missing backend, and deterministic profile selection.

The queen-sacrifice preference and its veto are tested with a legal historical principal variation and controlled scores. The live benchmark found two queen sacrifices in all four modes. Ordinary Stockfish also selected both of those moves, each with a forced mate. This run did not show an additional queen sacrifice from the personality selector.

The Windows walkthrough and batch launcher are included. Native Windows launch and GUI registration were unavailable in the test environment.

## Stockfish 17.1 benchmark

The 40-position set includes four queen-sacrifice examples, tactical and attacking positions, defenses, quiet middlegames, and simplified endgames. All FENs and listed motif moves passed legality checks. Each mode received a nominal 160,000 nodes per position with one thread and 32 MiB hash. A separate 420,000-node root-restricted pass compared the chosen moves.

| Metric | Stockfish | Competitive | Tal | Extreme |
|---|---:|---:|---:|---:|
| Average objective loss (cp) | 0.00 | 3.21 | 3.68 | 5.68 |
| Maximum objective loss (cp) | 0 | 50 | 50 | 50 |
| Moves different from Stockfish | 0 | 13 | 14 | 16 |
| Personality overrides of the primary MultiPV leader | 0 | 5 | 6 | 8 |
| Objectively justified sacrifices | 2 | 3 | 3 | 4 |
| Queen sacrifices | 2 | 2 | 2 | 2 |
| Average king-pressure change | +0.171 | +0.184 | +0.184 | +0.167 |
| Average search time (ms) | 414.03 | 389.99 | 391.32 | 392.01 |
| Average reported nodes | 148,703 | 159,340 | 159,340 | 159,340 |
| Nominal node target exceeded | 36 | 0 | 0 | 0 |
| Defensive rechecks completed / attempted | 0 / 0 | 1 / 1 | 2 / 2 | 1 / 2 |
| Mate regressions | 0 | 0 | 0 | 0 |
| Illegal moves | 0 | 0 | 0 | 0 |
| Engine errors | 0 | 0 | 0 | 0 |

Centipawn losses are averaged over 34 comparisons per mode. Four additional positions had comparable mate evaluations, and two lacked a stable reference group. King-pressure averages use the 38 positions with reference lines. Loss is measured against the ordinary Stockfish move on the independent pass. The in-search safety caps apply to the score estimates available at selection time, which can differ from the reference pass. MultiPV search itself can produce a different leader from single-PV Stockfish, so the personality override row measures the selector's direct contribution. Ordinary Stockfish reports slight node-limit overshoots in this run and uses fewer nodes when it resolves a mate early.

Tal chose `Rd1+` over `Nc3` in the Berlin endgame after a completed defensive recheck. The independent comparison put the move 3 cp behind. Extreme chose `e5` in the Benoni position, where the independent principal variation identified a compensated knight sacrifice and a 44 cp loss relative to Stockfish's `Bb5+`.

These are position-suite results. They provide neither an Elo estimate nor a head-to-head strength comparison. Search timings are specific to the test environment. The full per-position output is in `benchmark_results.json`.
