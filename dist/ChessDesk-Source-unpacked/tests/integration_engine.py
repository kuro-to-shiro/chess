import queue
import random
import time
import unittest
from unittest.mock import patch
import chess
from engine_service import EngineService
from training import choose_mistake


class EngineIntegration(unittest.TestCase):
    def setUp(self):
        self.service = EngineService()
        event = self.service.events.get(timeout=20)
        self.assertEqual(event[0], "ready", event)
        self.assertIn("Stockfish 19", event[1])

    def tearDown(self):
        self.service.close()
        self.service.thread.join(timeout=5)
        self.assertFalse(self.service.thread.is_alive())

    def test_both_colors(self):
        board = chess.Board()
        for token in range(4):
            self.service.search(board, .15, token)
            event = self.service.events.get(timeout=10)
            self.assertEqual(event[:2], ("move", token), event)
            self.assertIn(event[2], board.legal_moves)
            board.push(event[2])

    def test_cancel_and_replace_long_search(self):
        self.service.search(chess.Board(), 30, 1)
        time.sleep(.25)
        self.service.cancel()
        board = chess.Board()
        board.push_uci("e2e4")
        started = time.monotonic()
        self.service.search(board, .15, 2)
        event = self.service.events.get(timeout=5)
        self.assertEqual(event[:2], ("move", 2), event)
        self.assertIn(event[2], board.legal_moves)
        self.assertLess(time.monotonic()-started, 5)

    def test_forced_mate(self):
        board = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4"]:
            board.push_uci(move)
        self.service.search(board, .2, 7)
        event = self.service.events.get(timeout=5)
        self.assertEqual(event[:2], ("move", 7), event)
        self.assertEqual(event[2].uci(), "d8h4")
        board.push(event[2])
        self.assertTrue(board.is_checkmate())

    def collect(self, final_kind):
        events = []
        while True:
            event = self.service.events.get(timeout=15)
            self.assertNotIn(event[0], ("error", "fatal"), event)
            events.append(event)
            if event[0] == final_kind:
                return events

    def test_coach_detects_allowed_mate_before_reply(self):
        board = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4"]:
            board.push_uci(move)
        self.service.search(board, .1, 8, difficulty="800", review_ply=3, reply=False)
        events = self.collect("done")
        report = next(e[2] for e in events if e[0] == "review")
        self.assertEqual(report["grade"], "嚴重失誤")
        self.assertIn("將殺", report["after"])
        self.assertFalse(any(e[0] == "move" for e in events))

    def test_black_checkmate_final_move_is_reviewed(self):
        board = chess.Board()
        for move in ["f2f3", "e7e5", "g2g4", "d8h4"]:
            board.push_uci(move)
        self.service.search(board, .1, 9, difficulty="1100", review_ply=4, reply=False)
        events = self.collect("done")
        report = next(e[2] for e in events if e[0] == "review")
        self.assertEqual(report["grade"], "最佳")
        self.assertEqual(report["after"], "已將死對手")

    def test_limited_training_move_and_hidden_opportunity(self):
        self.service.rng = random.Random(1)
        board = chess.Board()
        for move in ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "d2d3", "g8f6", "b1c3", "d7d6"]:
            board.push_uci(move)
        with patch("engine_service.choose_mistake", wraps=choose_mistake) as selector:
            self.service.search(board, .15, 10, difficulty="800", coach=True)
            event = self.collect("move")[-1]
        selector.assert_called_once()
        move, info = event[2:]
        self.assertIn(move, board.legal_moves)
        self.assertEqual(info["difficulty"], "800")
        self.assertIsInstance(info["injected"], bool)
        self.assertEqual(info["opportunity"]["played_uci"], move.uci())
        if info["injected"]:
            # An eligible move is not guaranteed in every finite search. Check
            # its measured loss at selection time, not a later, deeper estimate.
            root, best, candidates, profile, _rng = selector.call_args.args
            chosen = next(i for i in candidates if i.get("pv", [None])[0] == move)
            loss = best["score"].pov(root.turn).score()-chosen["score"].pov(root.turn).score()
            self.assertGreaterEqual(loss, profile.min_loss)
            self.assertLessEqual(loss, profile.max_loss)

    def test_cancel_during_coaching(self):
        self.service.review_seconds = 30
        board = chess.Board()
        board.push_uci("e2e4")
        self.service.search(board, .1, 11, review_ply=1, coach=True)
        self.assertEqual(self.service.events.get(timeout=2), ("phase", 11, "review"))
        time.sleep(.2)
        self.service.search(chess.Board(), .1, 12)
        event = self.collect("move")[-1]
        self.assertEqual(event[1], 12)

    def test_real_piece_sacrifice_can_be_brilliant(self):
        board = chess.Board()
        for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "d6", "Nc3", "Bg4", "h3", "Bh5", "Nxe5"):
            board.push_san(san)
        self.service.search(board, .1, 13, review_ply=board.ply(), reply=False)
        events = self.collect("done")
        report = next(e[2] for e in events if e[0] == "review")
        self.assertEqual(report["grade"], "Brilliant", report)
        self.assertEqual(report["brilliant"]["route"], "sacrifice")
        self.assertEqual(report["brilliant"]["evidence"]["sacrifice"]["capture_uci"], "h5d1")

    def test_cold_shallow_search_is_not_warmed_by_previous_deep_search(self):
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        cancelled = self.service.cancelled
        self.service._analyse(board, .3, cancelled, root_moves=[move])
        low = self.service._cold_analysis(board, move, 128, cancelled)
        high = self.service._cold_analysis(board, move, 100000, cancelled)
        self.assertGreaterEqual(high["nodes"], low["nodes"]*10)
        self.assertGreaterEqual(high["depth"], low["depth"]+4)


if __name__ == "__main__":
    unittest.main()
