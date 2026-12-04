"""Training profiles and explainable, side-relative move reviews."""
from dataclasses import dataclass
import chess
import chess.engine


@dataclass(frozen=True)
class Difficulty:
    key: str
    label: str
    elo: int | None
    mistake_rate: float
    min_loss: int
    max_loss: int


DIFFICULTIES = (
    Difficulty("800", "新手 · 約 800 Elo", 800, .50, 100, 500),
    Difficulty("1100", "入門 · 約 1100 Elo", 1100, .35, 80, 350),
    Difficulty("1400", "初級 · 約 1400 Elo", 1400, .22, 60, 250),
    Difficulty("1700", "中級 · 約 1700 Elo", 1700, .14, 50, 180),
    Difficulty("2000", "進階 · 約 2000 Elo", 2000, .08, 40, 130),
    Difficulty("2400", "高手 · 約 2400 Elo", 2400, .04, 30, 100),
    Difficulty("full", "挑戰 · Stockfish 完整棋力", None, 0, 0, 0),
)
PROFILES = {d.key: d for d in DIFFICULTIES}
DEFAULT_DIFFICULTY = "1100"
STRONG_OPTIONS = {"Skill Level": 20, "UCI_LimitStrength": False}


def thinking_time(profile):
    """Internal response budgets; the player selects Elo, not a search clock."""
    return {"800": .4, "1100": .6, "1400": .9, "1700": 1.2,
            "2000": 1.7, "2400": 2.4, "full": 4.0}[profile.key]


def playing_options(profile, minimum=1320, maximum=3190):
    if profile.elo is None:
        return dict(STRONG_OPTIONS)
    if profile.elo < minimum:
        return {"Skill Level": 0, "UCI_LimitStrength": False}
    return {"UCI_LimitStrength": True, "UCI_Elo": min(maximum, max(minimum, profile.elo))}


def choose_mistake(board, best_info, candidates, profile, rng):
    """Only choose a measured, bounded loss; never force an arbitrary move."""
    best = best_info["score"].pov(board.turn)
    if best.is_mate():
        return None
    eligible = []
    for info in candidates:
        pv, score = info.get("pv", []), info.get("score")
        if not pv or pv[0] not in board.legal_moves or score is None:
            continue
        score = score.pov(board.turn)
        if score.is_mate() or info.get("lowerbound") or info.get("upperbound"):
            continue
        loss = best.score()-score.score()
        if profile.min_loss <= loss <= profile.max_loss:
            eligible.append(pv[0])
    return rng.choice(eligible) if eligible else None


def score_text(score):
    if score.is_mate():
        value = score.score(mate_score=100000)
        if score.mate() == 0:
            return "已將死對手" if value > 0 else "已被將死"
        return f"可在 {abs(score.mate())} 步內將殺" if value > 0 else f"對手可在 {abs(score.mate())} 步內將殺"
    return f"{score.score()/100:+.2f} 兵"


def grade_move(best, actual, same_move=False):
    """CP bands are this app's rubric, not a site's proprietary grades."""
    best_sign = (1 if best.score(mate_score=100000) > 0 else -1) if best.is_mate() else 0
    actual_sign = (1 if actual.score(mate_score=100000) > 0 else -1) if actual.is_mate() else 0
    if actual_sign < 0 and best_sign >= 0:
        return "嚴重失誤", None, "這步讓對手取得強制將殺；原本有走法可以避免。"
    if best_sign > 0 and actual_sign <= 0:
        return "錯失將殺", None, "原本能強制將殺，但這步沒有保留該路線。"
    if best_sign < 0 and actual_sign < 0:
        return "被迫敗勢", None, "引擎認為走棋前已被強制將殺；不把這步直接判成新失誤。"
    if actual_sign > 0:
        return ("最佳" if same_move else "很好"), 0, "保留了強制將殺的路線。"
    if best_sign < 0:
        return "待確認", None, "兩次搜尋對是否存在強制將殺的判斷不同，這步暫不評分。"
    loss = max(0, best.score()-actual.score())
    if same_move or loss <= 10:
        return "最佳", loss, "與引擎首選相同，或評估差距在 0.10 兵以內。"
    for ceiling, label in [(35, "很好"), (70, "尚可"), (130, "不精確"), (250, "失誤")]:
        if loss <= ceiling:
            return label, loss, f"相較當時的最佳走法，局面評估損失約 {loss/100:.2f} 兵。"
    return "嚴重失誤", loss, f"相較當時的最佳走法，局面評估損失約 {loss/100:.2f} 兵。"


def make_review(board, played, best_info, actual_score, actual_depth=None):
    best_move = best_info["pv"][0]
    best_score = best_info["score"].pov(board.turn)
    label, loss, explanation = grade_move(best_score, actual_score, played == best_move)
    variation = board.copy(stack=True)
    line = []
    for move in best_info["pv"][:4]:
        if move not in variation.legal_moves:
            break
        line.append(variation.san(move))
        variation.push(move)
    return {"ply": board.ply()+1, "position": board.fen(), "played_uci": played.uci(),
            "played_san": board.san(played), "best_uci": best_move.uci(),
            "best_san": board.san(best_move), "line": " → ".join(line),
            "grade": label, "loss_cp": loss, "explanation": explanation,
            "before": score_text(best_score), "after": score_text(actual_score),
            "depth": best_info.get("depth", 0), "actual_depth": actual_depth or best_info.get("depth", 0)}


def opportunity_feedback(previous_ai, review):
    if not previous_ai or not ((previous_ai.get("loss_cp") or 0) > 70 or
                               previous_ai.get("grade") in ("錯失將殺", "嚴重失誤")):
        return ""
    if review["grade"] in ("Brilliant", "最佳", "很好"):
        return "你把握了對手上一步留下的機會，找到了接近最佳的回應。"
    if review["grade"] == "尚可":
        return "你部分把握了對手留下的機會；仍有更有力的回應。"
    if review["grade"] == "被迫敗勢":
        return "對手雖然退讓，但引擎仍判定局面已被強制將殺。"
    if review["grade"] == "待確認":
        return "這步的分析仍待確認，暫不判定是否把握機會。"
    return "你錯過了對手上一步留下的機會；可比較下方的較佳路線。"
