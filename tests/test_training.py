import random
import unittest
import chess
import chess.engine as ce
from training import DIFFICULTIES, PROFILES, playing_options, grade_move, make_review, choose_mistake, opportunity_feedback


class TrainingTests(unittest.TestCase):
    def test_difficulty_ladder(self):
        self.assertEqual(len(DIFFICULTIES), 7)
        rates = [p.mistake_rate for p in DIFFICULTIES]
        self.assertEqual(rates, sorted(rates, reverse=True))
        self.assertFalse(playing_options(PROFILES["full"])["UCI_LimitStrength"])
        self.assertEqual(playing_options(PROFILES["800"])["Skill Level"], 0)
        self.assertEqual(playing_options(PROFILES["1400"])["UCI_Elo"], 1400)

    def test_grade_bands(self):
        for loss, grade in [(0,"最佳"), (10,"最佳"), (11,"很好"), (35,"很好"),
                            (36,"尚可"), (70,"尚可"), (71,"不精確"), (130,"不精確"),
                            (131,"失誤"), (250,"失誤"), (251,"嚴重失誤")]:
            with self.subTest(loss=loss):
                label, actual_loss, _ = grade_move(ce.Cp(100), ce.Cp(100-loss))
                self.assertEqual(label, grade)
                self.assertEqual(actual_loss, loss)

    def test_mates_are_not_fake_centipawns(self):
        self.assertEqual(grade_move(ce.Mate(3), ce.Cp(200))[0], "錯失將殺")
        self.assertEqual(grade_move(ce.Cp(0), ce.Mate(-2))[0], "嚴重失誤")
        self.assertEqual(grade_move(ce.Mate(-5), ce.Mate(-2))[0], "被迫敗勢")
        self.assertEqual(grade_move(ce.Mate(3), ce.Mate(5))[0], "很好")
        self.assertIsNone(grade_move(ce.Cp(0), ce.Mate(0))[1])
        self.assertEqual(grade_move(ce.Mate(-4), ce.Cp(-200))[0], "待確認")

    def test_review_black_perspective(self):
        board = chess.Board()
        board.push_uci("e2e4")
        best = {"pv": [chess.Move.from_uci("e7e5")], "score": ce.PovScore(ce.Cp(-50), chess.WHITE), "depth": 18}
        report = make_review(board, chess.Move.from_uci("a7a6"), best, ce.Cp(-150))
        self.assertEqual(report["loss_cp"], 200)
        self.assertEqual(report["grade"], "失誤")
        self.assertEqual(report["before"], "+0.50 兵")
        self.assertEqual(report["after"], "-1.50 兵")

    def test_bounded_mistake_and_no_candidate_fallback(self):
        board = chess.Board()
        def info(move, score):
            return {"pv": [chess.Move.from_uci(move)], "score": ce.PovScore(score, chess.WHITE)}
        best = info("e2e4", ce.Cp(40))
        candidates = [info("d2d4", ce.Cp(38)), info("a2a3", ce.Cp(-100)),
                      info("f2f3", ce.Cp(-600)), info("g2g4", ce.Mate(-2))]
        chosen = choose_mistake(board, best, candidates, PROFILES["800"], random.Random(4))
        self.assertEqual(chosen.uci(), "a2a3")
        self.assertIsNone(choose_mistake(board, best, candidates[:1], PROFILES["800"], random.Random(4)))
        self.assertIsNone(choose_mistake(board, info("e2e4", ce.Mate(3)), candidates, PROFILES["800"], random.Random(4)))

    def test_opportunity_requires_measured_ai_error(self):
        self.assertEqual(opportunity_feedback({"loss_cp": 20}, {"grade": "最佳"}), "")
        for grade, phrase in [("最佳", "把握"), ("尚可", "部分"), ("失誤", "錯過")]:
            self.assertIn(phrase, opportunity_feedback({"loss_cp": 200}, {"grade": grade}))
        self.assertIn("暫不判定", opportunity_feedback({"loss_cp": 200}, {"grade": "待確認"}))


if __name__ == "__main__":
    unittest.main()
