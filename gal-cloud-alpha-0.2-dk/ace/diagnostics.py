def uci_score(score):
    if score.is_mate():
        return f"mate {score.mate()}"
    return f"cp {score.score()}"


def human_score(score):
    return f"mate {score.mate():+}" if score.is_mate() else f"{score.score() / 100:+.2f}"


def info_lines(board, decision, elapsed_ms, debug):
    chosen = decision.candidate
    if chosen is not None and chosen.move == decision.move:
        position = board.copy(stack=False)
        legal_pv = []
        for move in chosen.pv:
            if not position.is_legal(move):
                break
            legal_pv.append(move.uci())
            position.push(move)
        yield (f"info depth {chosen.depth} score {uci_score(chosen.score)} "
               f"nodes {decision.nodes} time {elapsed_ms} pv {' '.join(legal_pv)}")
    if not debug:
        return
    for item in decision.evaluations:
        line = item.candidate
        features = item.features
        status = item.rejection or "eligible"
        loss = f"{item.loss} cp" if item.loss is not None else "mate comparison"
        verified_score = (f" ({human_score(item.verification.score)})"
                          if item.verification.score is not None else "")
        yield (f"info string {board.san(line.move)} | objective {human_score(line.score)} "
               f"| loss {loss} | depth {line.depth} | king {features.pressure:.2f} "
               f"(change {features.pressure_change:+.2f}) | initiative {features.initiative:.2f} "
               f"| tactics {features.tactical:.2f} | creativity {features.creativity:.2f} "
               f"| defense {features.difficulty:.2f} | compensation {features.sacrifice.compensation:.2f} "
               f"| {features.sacrifice.kind} | personality {item.personality:.2f} "
               f"| combined {item.combined:.2f} | {status} "
               f"| verification {item.verification.status}{verified_score}")
    if decision.move is not None:
        san = board.san(decision.move)
        best = f" | objective best {human_score(decision.best.score)}" if decision.best else ""
        yield f"info string selected {san}{best} | {decision.reason}"
