"""Compare Stockfish and each personality under identical nominal node limits."""
import argparse
import json
import platform
from dataclasses import replace
from pathlib import Path
from statistics import mean
import time

import chess
import chess.engine

from ace.backend import SearchControl, Stockfish
from ace.budget import Budget
from ace.config import PROFILES, Settings, find_stockfish, load_settings
from ace.diagnostics import uci_score
from ace.personality import PositionFeatures
from ace.search import BACKEND_ERRORS, choose
from ace.selection import objective_rejection


DIRECTORY = Path(__file__).resolve().parent
MODES = ("Stockfish", *(p for p in PROFILES if p != "DK"))


def load_positions():
    data = json.loads((DIRECTORY / "benchmark_positions.json").read_text(encoding="utf-8"))
    seen = set()
    for entry in data:
        board = chess.Board(entry["fen"])
        if not board.is_valid() or board.is_game_over() or entry["fen"] in seen:
            raise ValueError(f"invalid, finished, or duplicated benchmark position {entry['id']}")
        seen.add(entry["fen"])
        for uci in entry.get("motif_moves", []):
            move = chess.Move.from_uci(uci)
            if not board.is_legal(move):
                raise ValueError(f"illegal motif move {uci} in {entry['id']}")
    return data


def measure_run(backend, board, settings, mode, node_limit):
    errors = []
    started = time.perf_counter()
    analyzed = None
    classification = None
    objective = None
    attempts = completed = 0
    try:
        if mode == "Stockfish":
            engine = backend.ready(settings)
            # Standard full-strength Stockfish, single PV, no personality.
            info = engine.analyse(board, chess.engine.Limit(nodes=node_limit), game=object())
            pv = info.get("pv", ())
            move = pv[0] if pv else None
            depth, searched = info.get("depth"), info.get("nodes")
            objective = move
        else:
            budget = Budget(nodes=node_limit, threads=settings.threads)
            decision = choose(backend, board, replace(settings, profile=mode, debug=True),
                              budget, SearchControl(), object(), error=errors.append)
            move = decision.move
            analyzed = decision.candidate
            objective = decision.best.move if decision.best else move
            attempts = sum(item.verification.status in ("completed", "inconclusive")
                           for item in decision.evaluations)
            completed = sum(item.verification.status == "completed"
                            for item in decision.evaluations)
            depth = analyzed.depth if analyzed else None
            searched = decision.nodes
            classification = next((item for item in decision.evaluations
                                   if item.candidate.move == move), None)
    except BACKEND_ERRORS as exc:
        errors.append(str(exc))
        backend.close()
        move, depth, searched = None, None, None
    elapsed = (time.perf_counter() - started) * 1000
    return move, analyzed, classification, {
        "move": move.uci() if move else None,
        "san": board.san(move) if move and board.is_legal(move) else None,
        "illegal": move not in board.legal_moves,
        "errors": errors,
        "elapsed_ms": round(elapsed, 2),
        "reported_nodes": searched,
        "depth": depth,
        "primary_score": uci_score(analyzed.score) if analyzed else None,
        "objective_move": objective.uci() if objective else None,
        "reranked": bool(objective and move and objective != move),
        "verification_attempts": attempts,
        "verification_completed": completed,
        "verification": classification.verification.status if classification else "not run",
    }


def summary(records, mode, node_limit):
    results = [row["results"][mode] for row in records]
    comparable = [result["loss_cp"] for result in results if result["loss_cp"] is not None]
    measured_pressure = [result["king_pressure_change"] for result in results
                         if result["king_pressure_change"] is not None]
    nodes = [result["reported_nodes"] for result in results if result["reported_nodes"] is not None]
    return {
        "average_loss_cp": round(mean(comparable), 2) if comparable else None,
        "max_loss_cp": max(comparable, default=None),
        "cp_comparisons": len(comparable),
        "mate_regressions": sum(result["mate_regression"] for result in results),
        "deviations": sum(result["deviation"] for result in results),
        "personality_overrides": sum(result["reranked"] for result in results),
        "justified_sacrifices": sum(result["justified_sacrifice"] for result in results),
        "queen_sacrifices": sum(result["queen_sacrifice"] for result in results),
        "average_king_pressure_change": round(mean(measured_pressure), 3) if measured_pressure else None,
        "average_search_ms": round(mean(result["elapsed_ms"] for result in results), 2),
        "average_nodes": round(mean(nodes)) if nodes else None,
        "node_target_exceeded": sum(count > node_limit for count in nodes),
        "verification_attempts": sum(result["verification_attempts"] for result in results),
        "verification_completed": sum(result["verification_completed"] for result in results),
        "illegal_moves": sum(result["illegal"] for result in results),
        "engine_errors": sum(bool(result["errors"]) for result in results),
    }


def run(settings, nodes, judge_nodes):
    data = load_positions()
    backend = Stockfish()
    judge = Stockfish()
    records = []
    try:
        identity = backend.ready(settings).id
        backend.engine.ping()
        judge.ready(settings).ping()
        for entry in data:
            board = chess.Board(entry["fen"])
            context = PositionFeatures(board)
            results = {mode: measure_run(backend, board, settings, mode, nodes) for mode in MODES}
            roots = sorted({move for move, _, _, _ in results.values() if move in board.legal_moves},
                           key=chess.Move.uci)
            judge_pass = judge.analyse(board, chess.engine.Limit(nodes=judge_nodes), len(roots),
                                       SearchControl(), object(), root_moves=roots) if roots else None
            reference = ({candidate.move: candidate for candidate in judge_pass.candidates}
                         if judge_pass and judge_pass.comparable else {})
            baseline_move = results["Stockfish"][0]
            baseline = reference.get(baseline_move)
            scores = {}
            for mode, (move, analyzed, classification, report) in results.items():
                evaluated = reference.get(move)
                same = move == baseline_move and move is not None
                delta = None
                mate_regression = False
                if evaluated and baseline:
                    if evaluated.score.is_mate() or baseline.score.is_mate():
                        mate_regression = evaluated.score < baseline.score
                    else:
                        delta = max(0, baseline.score.score() - evaluated.score.score())
                features = context.measure(evaluated) if evaluated else None
                concession = features.sacrifice if features else None
                # A near-best defensive reply sampled during the actual search
                # can expose a credible offer absent from the judge's first PV.
                if classification is not None and (
                    concession is None or concession.kind == "None"
                ) and classification.verification.status == "completed":
                    concession = classification.features.sacrifice
                queen = concession is not None and "queen" in concession.kind.lower()
                justified = False
                if concession and concession.kind != "None" and evaluated and baseline:
                    profile = PROFILES[mode if mode != "Stockfish" else "Tal"]
                    safe = not objective_rejection(baseline.score, evaluated.score, profile,
                                                   board.is_check())
                    mate = evaluated.score.is_mate() and evaluated.score > chess.engine.Cp(0)
                    justified = safe and (mate or concession.compensation >= (0.46 if queen else 0.25))
                report.update({
                    "reference_score": uci_score(evaluated.score) if evaluated else None,
                    "loss_cp": delta, "deviation": bool(move and baseline_move and not same),
                    "mate_regression": mate_regression,
                    "sacrifice": concession.kind if concession else "None",
                    "justified_sacrifice": justified,
                    "queen_sacrifice": queen,
                    "king_pressure_change": round(features.pressure_change, 3) if features else None,
                })
                scores[mode] = report
            records.append({**entry, "results": scores})
        return {
            "stockfish": identity, "python": platform.python_version(),
            "platform": platform.platform(), "positions": len(records), "node_limit": nodes,
            "judge_node_limit": judge_nodes, "threads": settings.threads, "hash_mb": settings.hash_mb,
            "metrics": {mode: summary(records, mode, nodes) for mode in MODES},
            "positions_detail": records,
        }
    finally:
        backend.close()
        judge.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stockfish", help="local Stockfish executable")
    parser.add_argument("--nodes", type=int, default=160000, help="nodes per move selection")
    parser.add_argument("--judge-nodes", type=int, default=420000,
                        help="nodes for the independent root-restricted comparison")
    parser.add_argument("--out", type=Path, help="write full JSON results")
    args = parser.parse_args()
    if args.nodes < 1 or args.judge_nodes < 1:
        parser.error("node limits must be positive")
    try:
        configured = load_settings(DIRECTORY / "config.toml")
        # Keep published benchmark settings independent of local personality overrides.
        path = find_stockfish(args.stockfish or configured.stockfish_path)
        report = run(Settings(stockfish_path=path), args.nodes, args.judge_nodes)
    except (ValueError, *BACKEND_ERRORS) as exc:
        parser.exit(2, f"benchmark failed: {exc}\n")
    print(json.dumps({k: v for k, v in report.items() if k != "positions_detail"}, indent=2))
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(any(mode["engine_errors"] or mode["illegal_moves"] for mode in report["metrics"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
