"""Run full Tk/model/worker turns in an isolated, withdrawn test app."""
from pathlib import Path
import gc
import tempfile
import time
import tkinter as tk
import unittest
import chess
from app import ChessApp


class AppIntegration(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = ChessApp(self.root, Path(self.folder.name))
        self.app.play_menu_btn.invoke()
        self.wait_for(lambda: self.app.ready)

    def tearDown(self):
        self.app.close()
        self.app.engine.thread.join(timeout=5)
        self.app = None
        self.root = None
        gc.collect()  # Each withdrawn Tk fixture owns its interpreter on this thread.
        self.folder.cleanup()

    def wait_for(self, condition):
        deadline = time.monotonic()+20
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            self.assertIsNone(self.app.error)
            time.sleep(.02)
        self.assertTrue(condition(), "Timed out waiting for app")

    def test_white_turn_review_save_and_undo(self):
        self.app.new_game()
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.maybe_search()
        self.wait_for(lambda: not self.app.busy)
        self.assertEqual(self.app.game.board.ply(), 2)
        self.assertIn("1", self.app.reviews)
        self.assertIn("2", self.app.opportunities)
        self.assertEqual(self.app.shown_review, 1)
        self.assertEqual(len(self.app.history.get_children()), 1)
        saved = self.app.game.board.fen()
        self.app.reviews = {}
        self.app._restore()
        self.assertEqual(self.app.game.board.fen(), saved)
        self.assertIn("1", self.app.reviews)
        self.app.undo()
        self.assertEqual(self.app.game.board.ply(), 0)
        self.assertFalse(self.app.reviews)

    def test_black_ai_first_then_player_is_reviewed(self):
        self.app.side.set("black")
        self.app.new_game()
        self.wait_for(lambda: not self.app.busy)
        self.assertEqual(self.app.game.board.ply(), 1)
        self.assertTrue(self.app.game.human_turn)
        self.assertFalse(self.app.reviews)
        self.app.game.move(next(iter(self.app.game.board.legal_moves)))
        self.app.maybe_search()
        self.wait_for(lambda: not self.app.busy)
        self.assertEqual(self.app.game.board.ply(), 3)
        self.assertIn("2", self.app.reviews)
        self.assertEqual(self.app.shown_review, 2)
        self.assertTrue(self.app.game.human_turn)


if __name__ == "__main__":
    unittest.main()
