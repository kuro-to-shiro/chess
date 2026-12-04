import unittest
import chess
import chess.engine as ce
from brilliant import offered_sacrifice, exchange_gain, apply_brilliant, quality_candidate
from training import make_review, opportunity_feedback


def legal_trap():
    board = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "d6", "Nc3", "Bg4", "h3", "Bh5"):
        board.push_san(san)
    return board


class BrilliantTests(unittest.TestCase):
    def info(self, board, move, cp, nodes=100000, depth=16):
        return {"pv": [chess.Move.from_uci(move)], "score": ce.PovScore(ce.Cp(cp), board.turn),
                "nodes": nodes, "depth": depth}

    def test_new_sacrifice_can_offer_an_unmoved_queen(self):
        board = legal_trap()
        before = board.fen()
        evidence = offered_sacrifice(board, chess.Move.from_uci("f3e5"))
        self.assertEqual(evidence["square"], "d1")
        self.assertEqual(evidence["capture_uci"], "h5d1")
        self.assertEqual(evidence["net_loss_cp"], 470)
        self.assertEqual(board.fen(), before)

    def test_equal_exchange_and_old_hanging_piece_are_not_sacrifices(self):
        board = chess.Board("4k3/8/8/8/1p6/r7/8/R3K3 w - - 0 1")
        self.assertTrue(board.is_valid())
        self.assertIsNone(offered_sacrifice(board, chess.Move.from_uci("a1a3")))
        board = chess.Board("r3k3/8/8/8/8/8/6P1/R3K3 w - - 0 1")
        self.assertIsNone(offered_sacrifice(board, chess.Move.from_uci("g2g3")))

    def test_pinned_attacker_cannot_prove_a_sacrifice(self):
        board = chess.Board("4k3/3Nr3/8/8/6B1/8/6P1/4R1K1 w - - 0 1")
        self.assertTrue(board.is_valid())
        board.push_uci("g2g3")
        self.assertNotIn(chess.Move.from_uci("e7d7"), board.legal_moves)
        self.assertEqual(exchange_gain(board, chess.D7), 0)

    def test_sound_sacrifice_upgrades_without_changing_score_loss(self):
        board = legal_trap()
        move = chess.Move.from_uci("f3e5")
        report = make_review(board, move, self.info(board, move.uci(), 240), ce.Cp(240))
        result = apply_brilliant(board, report, ce.Cp(240), self.info(board, "g2g4", 130), offered_sacrifice(board, move))
        self.assertEqual(result["grade"], "Brilliant")
        self.assertEqual(result["loss_cp"], 0)
        self.assertEqual(result["brilliant"]["route"], "sacrifice")
        self.assertEqual(report["grade"], "最佳")
        self.assertIn("把握", opportunity_feedback({"loss_cp": 200}, result))

    def test_already_winning_alternative_or_bad_sacrifice_blocks_award(self):
        board = legal_trap()
        move = chess.Move.from_uci("f3e5")
        evidence = offered_sacrifice(board, move)
        best = self.info(board, move.uci(), 700)
        report = make_review(board, move, best, ce.Cp(700))
        result = apply_brilliant(board, report, ce.Cp(700), self.info(board, "g2g4", 300), evidence)
        self.assertEqual(result["grade"], "最佳")
        report = make_review(board, move, self.info(board, "g2g4", 700), ce.Cp(-300))
        result = apply_brilliant(board, report, ce.Cp(-300), self.info(board, "g2g4", 100), evidence)
        self.assertEqual(result["grade"], "嚴重失誤")

    def test_shallow_bad_deep_good_can_qualify_without_sacrifice(self):
        # Supplied engine estimates isolate the policy from engine timing variations.
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        deep = self.info(board, move.uci(), 220, nodes=100000, depth=16)
        shallow = self.info(board, move.uci(), -100, nodes=128, depth=2)
        report = make_review(board, move, deep, ce.Cp(220))
        alternative = self.info(board, "d2d4", 50)
        result = apply_brilliant(board, report, ce.Cp(220), alternative, shallow=shallow, deep=deep)
        self.assertEqual(result["grade"], "Brilliant")
        self.assertEqual(result["brilliant"]["route"], "search_reversal")
        shallow["score"] = ce.PovScore(ce.Cp(50), chess.WHITE)
        result = apply_brilliant(board, report, ce.Cp(220), alternative, shallow=shallow, deep=deep)
        self.assertEqual(result["grade"], "最佳")

    def test_tiny_or_shallow_confirmation_cannot_create_brilliance(self):
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        best = self.info(board, move.uci(), 220)
        report = make_review(board, move, best, ce.Cp(220))
        shallow = self.info(board, move.uci(), -100, nodes=128, depth=3)
        deep = self.info(board, move.uci(), 220, nodes=200, depth=4)
        result = apply_brilliant(board, report, ce.Cp(220), self.info(board, "d2d4", 50), shallow=shallow, deep=deep)
        self.assertEqual(result["grade"], "最佳")

    def test_black_perspective_and_material_are_consistent(self):
        board = legal_trap().mirror()
        move = chess.Move.from_uci("f6e4")
        best = self.info(board, move.uci(), 240)
        # Represent the same +240 for Black as -240 from White.
        best["score"] = ce.PovScore(ce.Cp(-240), chess.WHITE)
        report = make_review(board, move, best, ce.Cp(240))
        result = apply_brilliant(board, report, ce.Cp(240), self.info(board, "g7g5", 130), offered_sacrifice(board, move))
        self.assertEqual(result["grade"], "Brilliant")
        self.assertEqual(result["brilliant"]["evidence"]["sacrifice"]["square"], "d8")

    def test_mate_does_not_automatically_mean_brilliant(self):
        board = chess.Board()
        for move in ("f2f3", "e7e5", "g2g4"):
            board.push_uci(move)
        move = chess.Move.from_uci("d8h4")
        info = {"pv": [move], "score": ce.PovScore(ce.Mate(1), chess.BLACK)}
        report = make_review(board, move, info, ce.MateGiven)
        result = apply_brilliant(board, report, ce.MateGiven, self.info(board, "b8c6", 0))
        self.assertEqual(result["grade"], "最佳")

    def test_only_legal_move_and_losing_positions_do_not_qualify(self):
        board = chess.Board("r7/8/8/8/8/2k5/8/K7 w - - 0 1")
        self.assertTrue(board.is_valid())
        self.assertEqual(board.legal_moves.count(), 1)
        move = next(iter(board.legal_moves))
        report = make_review(board, move, self.info(board, move.uci(), 0), ce.Cp(0))
        self.assertFalse(quality_candidate(board, report, ce.Cp(0)))
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        report = make_review(board, move, self.info(board, move.uci(), -51), ce.Cp(-51))
        self.assertFalse(quality_candidate(board, report, ce.Cp(-51)))


if __name__ == "__main__":
    unittest.main()
