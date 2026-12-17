"""Conservative, evidence-based heuristics inspired by NDpatzer (2025).

These thresholds are Chess Desk rules, not Chess.com's proprietary classifier
and not the Leela/Maia neural model in Zaidi & Guerzhoy (2024).
"""
import chess
from training import score_text

SOURCE_URL = "https://lichess.org/@/NDpatzer/blog/science-of-chess-what-makes-a-move-seem-brilliant/wtFdMXzO"
SHALLOW_NODES = 128
DEEP_NODES = 100000
NEAR_BEST_CP = 35
NONLOSING_CP = -50
ALREADY_WINNING_CP = 250
MIN_SACRIFICE_CP = 150
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
PIECES_ZH = {chess.KNIGHT: "馬", chess.BISHOP: "象", chess.ROOK: "車", chess.QUEEN: "后"}


def captured_value(board, move):
    if board.is_en_passant(move):
        return 100
    victim = board.piece_at(move.to_square)
    return VALUES[victim.piece_type] if victim else 0


def exchange_gain(board, target, depth=0, budget=None):
    """Legal same-square exchanges with optional recapture; None means unproven.

    Pins and king safety use python-chess's legal moves. This is a local
    material calculation, not a substitute for the full engine evaluation.
    """
    if budget is None:
        budget = [512]
    captures = [m for m in board.generate_legal_captures() if m.to_square == target]
    if not captures:
        return 0
    if depth >= 8 or budget[0] <= 0:
        return None
    best = 0
    for move in captures:
        budget[0] -= 1
        gain = captured_value(board, move)
        if move.promotion:
            gain += VALUES[move.promotion]-100
        after = board.copy(stack=False)
        after.push(move)
        reply = exchange_gain(after, target, depth+1, budget)
        if reply is None:
            return None
        best = max(best, gain-reply)
    return best


def offered_sacrifice(board, played):
    """Find a newly offered non-pawn piece, excluding trades and old threats."""
    after = board.copy(stack=False)
    after.push(played)
    if after.is_game_over():
        return None
    immediate_gain = captured_value(board, played)
    if played.promotion:
        immediate_gain += VALUES[played.promotion]-100
    baseline = board.copy(stack=False)
    baseline.turn = not board.turn
    baseline.ep_square = None
    found = []
    for target, piece in after.piece_map().items():
        if piece.color != board.turn or piece.piece_type not in PIECES_ZH:
            continue
        if target == played.to_square and played.promotion:
            continue  # A newly promoted queen was a pawn, not a queen investment.
        captures = [m for m in after.generate_legal_captures() if m.to_square == target]
        if not captures:
            continue
        gain = exchange_gain(after, target)
        if gain is None or gain-immediate_gain < MIN_SACRIFICE_CP:
            continue
        previous_square = played.from_square if target == played.to_square else target
        previous_piece = board.piece_at(previous_square)
        if previous_piece != piece:
            continue
        old_gain = exchange_gain(baseline, previous_square)
        if old_gain is None or gain-old_gain < MIN_SACRIFICE_CP:
            continue
        # Record a capture that actually gives the opponent material, not an arbitrary reply.
        for capture in captures:
            follow = after.copy(stack=False)
            follow.push(capture)
            recapture = exchange_gain(follow, target)
            if recapture is None:
                continue
            value = captured_value(after, capture)
            if capture.promotion:
                value += VALUES[capture.promotion]-100
            if value-recapture-immediate_gain >= MIN_SACRIFICE_CP:
                found.append({"square": chess.square_name(target), "piece": PIECES_ZH[piece.piece_type],
                              "capture_uci": capture.uci(), "capture_san": after.san(capture),
                              "net_loss_cp": value-recapture-immediate_gain,
                              "new_loss_cp": gain-old_gain})
                break
    return max(found, key=lambda item: item["net_loss_cp"]) if found else None


def quality_candidate(board, review, actual):
    if review.get("grade") not in ("最佳", "很好"):
        return False
    loss = review.get("loss_cp")
    if loss is None or not 0 <= loss <= NEAR_BEST_CP or board.legal_moves.count() < 2:
        return False
    return actual.score(mate_score=100000) >= NONLOSING_CP


def apply_brilliant(board, review, actual, alternative_info, sacrifice=None, shallow=None, deep=None):
    """Upgrade only when all evidence is present; keep the original numerical loss."""
    if not quality_candidate(board, review, actual):
        return review
    played = chess.Move.from_uci(review["played_uci"])
    after = board.copy(stack=False)
    after.push(played)
    if after.is_game_over():
        return review  # Obvious final checkmates and forced moves are not auto-brilliancies.
    if not alternative_info or alternative_info.get("lowerbound") or alternative_info.get("upperbound"):
        return review
    pv = alternative_info.get("pv", [])
    if not pv or pv[0] == played or pv[0] not in board.legal_moves or "score" not in alternative_info:
        return review
    alternative = alternative_info["score"].pov(board.turn)
    if alternative.score(mate_score=100000) >= ALREADY_WINNING_CP:
        return review
    evidence = {"alternative": board.san(pv[0]), "alternative_score": score_text(alternative),
                "alternative_depth": alternative_info.get("depth", 0),
                "full_score": score_text(actual)}
    route = None
    if sacrifice and sacrifice.get("net_loss_cp", 0) >= MIN_SACRIFICE_CP and sacrifice.get("new_loss_cp", 0) >= MIN_SACRIFICE_CP:
        route = "sacrifice"
        evidence["sacrifice"] = sacrifice
        reason = (f"精彩棄子：{sacrifice['piece']}可被 {sacrifice['capture_san']} 吃掉，局部換子淨投入約 "
                  f"{sacrifice['net_loss_cp']/100:.2f} 兵；完整搜尋仍認為局面可維持。其他走法未達大勝門檻。")
    elif shallow and deep and not any(i.get("lowerbound") or i.get("upperbound") for i in (shallow, deep)):
        low = shallow["score"].pov(board.turn)
        high = deep["score"].pov(board.turn)
        if (not low.is_mate() and low.score() <= -50 and high.score(mate_score=100000) >= 100 and
                actual.score(mate_score=100000) >= 100 and
                high.score(mate_score=100000)-low.score() >= 150 and
                high.score(mate_score=100000)-alternative.score(mate_score=100000) >= 100 and
                shallow.get("nodes", 0) > 0 and deep.get("nodes", 0) >= 10*shallow["nodes"] and
                deep.get("depth", 0) >= shallow.get("depth", 0)+4):
            route = "search_reversal"
            evidence.update(shallow_score=score_text(low), deep_score=score_text(high),
                            shallow_nodes=shallow["nodes"], deep_nodes=deep["nodes"],
                            shallow_depth=shallow["depth"], deep_depth=deep["depth"])
            reason = (f"精彩構想：短搜尋評為 {score_text(low)}，深入搜尋改評 {score_text(high)}；"
                      "這步接近首選，且比其他走法的評估高至少 1.00 兵。")
    if route is None:
        return review
    result = dict(review)
    result.update(grade="Brilliant", explanation=reason,
                  brilliant={"rule_version": 1, "route": route, "source": SOURCE_URL,
                             "original_grade": review["grade"], "evidence": evidence})
    return result
