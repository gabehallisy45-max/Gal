"""Reverse move selection using a complete, equal-depth MultiPV iteration."""
from .selection import Decision, Evaluation, objective_loss


def choose_worst(analysis, legal, nodes):
    expected = set(legal)
    lines = analysis.candidates
    if (not lines or len(lines) != len(expected)
            or {line.move for line in lines} != expected
            or len({line.depth for line in lines}) != 1
            or any(line.depth < 1 for line in lines)):
        return Decision(min(expected, key=lambda m: m.uci()),
                        reason="DK incomplete: no complete all-move analysis", nodes=nodes)
    # Scores are already from the root side's perspective. python-chess orders
    # losing mates before centipawn scores, with shorter losing mates worst.
    best = max(sorted(lines, key=lambda line: line.move.uci()), key=lambda line: line.score)
    worst = min(lines, key=lambda line: (line.score, line.move.uci()))
    evaluations = tuple(Evaluation(line, objective_loss(best.score, line.score)) for line in lines)
    return Decision(worst.move, worst, best, evaluations,
                    f"DK: lowest evaluated move of {len(lines)} legal moves at depth {worst.depth}", nodes)
