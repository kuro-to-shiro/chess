"""Own-app widget/model tests; no desktop input or user save files."""
import gc
import queue
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import chess
import chess.engine as ce
from app import ChessApp
from guide_ui import LESSONS
from endgame import PUZZLE_SEEDS, Puzzle
from training import make_review, PROFILES, thinking_time


class FakeEngine:
    def __init__(self):
        self.events = queue.Queue()
        self.calls = []
    def search(self, *args, **kwargs):
        self.calls.append((args, kwargs))
    def cancel(self):
        pass
    def close(self):
        pass


class AppTrainingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = tk.Tk()
        self.root.withdraw()
        self.mock = patch("app.EngineService", FakeEngine)
        self.mock.start()
        self.app = ChessApp(self.root, Path(self.folder.name))
        self.app.ready = True
        self.app.show_play()

    def tearDown(self):
        self.app.close()
        self.mock.stop()
        self.folder.cleanup()
        # Collect cyclic Tk widgets here before a later engine thread can collect them.
        del self.app, self.root
        gc.collect()

    def review(self, board, uci):
        move = chess.Move.from_uci(uci)
        return make_review(board, move, {"pv": [move], "score": ce.PovScore(ce.Cp(20), board.turn), "depth": 18}, ce.Cp(20))

    def test_guide_exercises_are_independent_of_game_and_replay(self):
        app, root = self.app, self.root
        app.game.move(chess.Move.from_uci("d2d4"))
        app.replay.game.play(chess.Move.from_uci("c2c4"))
        app.show_menu()
        original = app.game.board.fen(), app.replay.game.pgn()
        root.attributes("-alpha", 0)
        root.geometry("920x660")
        root.deiconify()
        root.update()
        button = app.menu_page.guide_button
        self.assertLess(button.winfo_y()+button.winfo_height(), app.mode_buttons[0].winfo_y())
        button.invoke()
        root.update()
        guide = app.guide
        self.assertIs(app.page, guide.frame)

        def press(widget, **coords):
            widget.event_generate("<ButtonPress-1>", **coords)
            widget.event_generate("<ButtonRelease-1>", **coords)

        def jump(name):
            index = next(i for i, step in enumerate(LESSONS) if step.target == name)
            guide.choices.current(index)
            guide.choices.event_generate("<<ComboboxSelected>>")
            root.update()
            self.assertEqual(guide.index, index)

        def click(square):
            x, y = guide.origin
            press(guide.canvas, x=x+chess.square_file(square)*guide.cell+guide.cell//2,
                                        y=y+(7-chess.square_rank(square))*guide.cell+guide.cell//2)

        press(app.mode_buttons[0], x=40, y=40)
        root.update()
        self.assertIs(app.page, guide.frame)
        self.assertIn(app.start_btn, guide.targets)
        press(app.start_btn)
        root.update()
        self.assertIsNone(app.setup_dialog)
        self.assertIs(guide.canvas, app.canvas)
        click(chess.E2)
        click(chess.E3)
        self.assertEqual(guide.board.fen(), chess.STARTING_FEN)
        click(chess.E2)
        click(chess.E4)
        self.assertEqual(guide.board.peek().uci(), "e7e5")
        guide.reset.invoke()
        self.assertEqual(guide.board.fen(), chess.STARTING_FEN)
        guide.next_button.invoke()
        click(chess.G1)
        click(chess.F3)
        self.assertTrue(guide.canvas.find_withtag("move-grade-symbol"))
        jump("tools")
        press(app.flip_btn)
        self.assertFalse(guide.white_bottom)
        self.assertTrue(app.white_bottom)
        jump("mate")
        click(chess.B6)
        click(chess.B7)
        self.assertTrue(guide.board.is_checkmate())
        guide.next_button.invoke()
        click(chess.C2)
        click(chess.H2)
        self.assertEqual(guide.arrow.uci(), "h2h8")
        click(chess.H2)
        click(chess.H8)
        self.assertIsNone(guide.arrow)
        self.assertEqual(guide.board.piece_type_at(chess.H8), chess.QUEEN)
        jump("select")
        tree = app.replay.main_tree
        x, y, w, h = tree.bbox("1")
        press(tree, x=x+w//2, y=y+h//2)
        root.update()
        self.assertEqual(guide.lesson.target, "branch")
        click(chess.C7)
        click(chess.C5)
        self.assertEqual(guide.board.peek().uci(), "c7c5")
        guide.next_button.invoke()
        root.update()
        press(app.replay.latest_button)
        self.assertEqual(guide.board.peek().uci(), "e7e5")
        jump("hint")
        press(app.replay.hint_button)
        root.update()
        self.assertTrue(guide.canvas.find_withtag("best-arrow"))
        press(guide.canvas)
        self.assertFalse(guide.canvas.find_withtag("best-arrow"))
        guide.next_button.invoke()
        guide.previous.invoke()
        self.assertEqual(guide.lesson.target, "hint")
        guide.next_button.invoke()
        guide.next_button.invoke()
        guide.next_button.invoke()
        self.assertIs(app.page, app.menu_page)
        button.invoke()
        self.assertEqual(guide.index, 0)
        jump("finish")
        press(app.mode_buttons[0], x=40, y=40)
        self.assertIs(app.page, app.play_page)
        app.show_menu()
        button.invoke()
        app._deselect()
        self.assertIs(app.page, app.menu_page)
        self.assertEqual(original, (app.game.board.fen(), app.replay.game.pgn()))

    def test_guide_layout_demos_and_cleanup(self):
        app, root, guide = self.app, self.root, self.app.guide
        app.show_menu()
        root.attributes("-alpha", 0)
        root.geometry("920x660")
        root.deiconify()
        root.update()
        original_tags = app.canvas.bindtags()
        original_mode = app.endgame.mode.get()
        app.show_guide()
        for index, step in enumerate(LESSONS):
            guide.show(index)
            root.update()
            left, top, right, bottom = guide.bounds
            card = guide.card
            x, y = card.winfo_x(), card.winfo_y()
            w, h = card.winfo_width(), card.winfo_height()
            self.assertTrue(x+w <= left or x >= right or y+h <= top or y >= bottom, step.title)
            self.assertLessEqual(y+h, guide.footer.winfo_rooty()-root.winfo_rooty())
            self.assertTrue(all(item.winfo_ismapped() for item in guide.spot.lines))
            if step.moves:
                guide.demo.invoke()
                self.assertIsNotNone(guide.timer)
                guide.demo.invoke()
                self.assertIsNone(guide.timer)
                guide.demo.invoke()
                while guide.timer:
                    root.after_cancel(guide.timer)
                    guide.tick()
                self.assertIsNone(guide.arrow)
                self.assertEqual(guide.prompt.cget("text"), step.success)
        guide.show(2)
        guide.demo.invoke()
        guide.skip.invoke()
        root.update()
        self.assertIsNone(guide.timer)
        self.assertFalse(guide.card.winfo_ismapped())
        self.assertEqual(app.canvas.bindtags(), original_tags)
        self.assertEqual(app.endgame.mode.get(), original_mode)
        self.assertIs(app.page, app.menu_page)

    def test_default_and_legacy_save_compatibility(self):
        self.assertEqual(self.app.profile().key, "1100")
        self.app.game.move(chess.Move.from_uci("e2e4"))
        report = self.review(chess.Board(), "e2e4")
        self.app.reviews["1"] = report
        self.app.difficulty.set(PROFILES["1700"].label)
        self.app.save()
        self.app.reviews = {}
        self.app._restore()
        self.assertEqual(self.app.profile().key, "1700")
        self.assertEqual(self.app.reviews["1"]["grade"], "最佳")

    def test_final_human_move_still_gets_review(self):
        self.app.started = True
        self.app.game.human = chess.BLACK
        for move in ["f2f3", "e7e5", "g2g4", "d8h4"]:
            self.app.game.move(chess.Move.from_uci(move))
        self.app.maybe_search()
        args, options = self.app.engine.calls[-1]
        self.assertEqual(options["review_ply"], 4)
        self.assertFalse(options["reply"])
        self.assertTrue(self.app.busy)

    def test_legacy_save_without_training_fields(self):
        data = {"game": {"moves": ["e2e4"], "human": "white", "result": None},
                "seconds": "5 秒", "started": True}
        (Path(self.folder.name)/"game.json").write_text(json.dumps(data), encoding="utf-8")
        self.app._restore()
        self.assertEqual(self.app.game.board.peek().uci(), "e2e4")
        self.assertFalse(hasattr(self.app, "seconds"))
        self.assertEqual(self.app.profile().key, "1100")
        self.assertFalse(self.app.reviews)
        self.app.started = True
        self.app.maybe_search()
        self.assertEqual(self.app.engine.calls[-1][0][1], thinking_time(PROFILES["1100"]))

    def test_corrupt_report_from_another_position_is_discarded(self):
        self.app.game.move(chess.Move.from_uci("e2e4"))
        report = self.review(chess.Board(), "e2e4")
        report["position"] = "different position"
        self.assertEqual(self.app.valid_reports({"1": report}, chess.WHITE), {})

    def test_ai_error_is_hidden_and_old_token_is_ignored(self):
        self.app.started = True
        self.app.game.human = chess.BLACK
        self.app.busy = True
        ai_report = self.review(chess.Board(), "e2e4")
        self.app.engine.events.put(("move", self.app.token, chess.Move.from_uci("e2e4"),
                                    {"difficulty": "1100", "opportunity": ai_report}))
        self.app._poll()
        self.assertIn("1", self.app.opportunities)
        self.assertEqual(self.app.review_title.get(), "每一步，學會更多")
        self.assertFalse(self.app.reviews)
        self.app.engine.events.put(("review", self.app.token-1, ai_report))
        self.app._poll()
        self.assertFalse(self.app.reviews)

    def test_undo_removes_future_reports_and_keeps_prior_ai_marker(self):
        self.app.started = True
        before = chess.Board()
        self.app.reviews["1"] = self.review(before, "e2e4")
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.game.move(chess.Move.from_uci("e7e5"))
        self.app.opportunities["2"] = {"loss_cp": 120}
        self.app.undo()
        self.assertFalse(self.app.reviews)
        self.assertFalse(self.app.opportunities)
        self.assertEqual(self.app.game.board.fen(), chess.STARTING_FEN)

    def draw_sized_board(self):
        with patch.object(self.app.canvas, "winfo_width", return_value=640), patch.object(self.app.canvas, "winfo_height", return_value=640):
            self.app.draw_board()

    def badge_text(self):
        return [self.app.canvas.itemcget(item, "text") for item in self.app.canvas.find_withtag("move-grade-symbol")]

    def test_badge_survives_reply_and_follows_flipped_board(self):
        self.app.reviews["1"] = self.review(chess.Board(), "e2e4")
        for move in ["e2e4", "e7e5"]:
            self.app.game.move(chess.Move.from_uci(move))
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["★"])
        item = self.app.canvas.find_withtag("move-grade-symbol")[0]
        x, y = self.app.canvas.coords(item)
        ox, oy = self.app.origin
        self.assertGreater(x, ox+4.5*self.app.cell)
        self.assertLess(y, oy+4.5*self.app.cell)
        self.app.white_bottom = False
        self.draw_sized_board()
        x, y = self.app.canvas.coords(self.app.canvas.find_withtag("move-grade-symbol")[0])
        self.assertGreater(x, ox+3.5*self.app.cell)
        self.assertLess(x, ox+4*self.app.cell)
        self.assertGreater(y, oy+3*self.app.cell)
        self.assertLess(y, oy+3.5*self.app.cell)

    def test_captured_piece_does_not_mark_capturing_opponent(self):
        for move in ["e2e4", "b8c6"]:
            self.app.game.move(chess.Move.from_uci(move))
        report = self.review(self.app.game.board, "f1a6")
        report["grade"] = "嚴重失誤"
        self.app.reviews["3"] = report
        self.app.game.move(chess.Move.from_uci("f1a6"))
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["??"])
        self.app.game.move(chess.Move.from_uci("b7a6"))
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), [])
        self.assertIn("嚴重失誤", self.app.board_feedback.cget("text"))

    def test_pending_next_move_replaces_old_grade_and_new_game_clears_it(self):
        self.app.started = True
        self.app.reviews["1"] = self.review(chess.Board(), "e2e4")
        for move in ["e2e4", "e7e5", "g1f3"]:
            self.app.game.move(chess.Move.from_uci(move))
        self.app.busy = True
        self.app.phase = "review"
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["…"])
        self.assertNotIn("最佳", self.app.board_feedback.cget("text"))
        with patch("app.messagebox.askyesno", return_value=True):
            self.app.new_game()
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), [])

    def test_sidebar_history_does_not_put_old_grade_on_current_piece(self):
        self.app.reviews["1"] = self.review(chess.Board(), "e2e4")
        for move in ["e2e4", "e7e5"]:
            self.app.game.move(chess.Move.from_uci(move))
        report = self.review(self.app.game.board, "g1f3")
        report["grade"] = "失誤"
        self.app.reviews["3"] = report
        self.app.game.move(chess.Move.from_uci("g1f3"))
        self.app.show_review(1)
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["?"])
        self.assertIn("Nf3", self.app.board_feedback.cget("text"))
        self.app.undo()
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["★"])

    def test_brilliant_badge_evidence_and_count_survive_save(self):
        report = self.review(chess.Board(), "e2e4")
        report["grade"] = "Brilliant"
        report["brilliant"] = {"rule_version": 1, "route": "search_reversal", "evidence": {"deep_nodes": 100000}}
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.reviews["1"] = report
        self.app.show_review(1)
        self.draw_sized_board()
        self.assertEqual(self.badge_text(), ["!!"])
        self.assertIn("精彩", self.app.board_feedback.cget("text"))
        self.assertIn("精彩 1 步", self.app.review_stats.get())
        self.app.save()
        self.app.reviews = {}
        self.app._restore()
        self.assertEqual(self.app.reviews["1"]["brilliant"], report["brilliant"])

    def test_notation_sidebar_has_no_grade_column_or_time_control(self):
        self.assertEqual(tuple(self.app.history["columns"]), ("n", "w", "b"))
        self.assertFalse(hasattr(self.app, "tabs"))
        self.assertFalse(hasattr(self.app, "seconds"))
        for button in (self.app.resign_btn, self.app.undo_btn, self.app.flip_btn, self.app.export_btn):
            self.assertEqual(button.cget("text"), "")
            self.assertTrue(button.cget("image"))

    def test_icon_actions_undo_flip_and_export_work(self):
        self.app.started = True
        for move in ("e2e4", "e7e5"):
            self.app.game.move(chess.Move.from_uci(move))
        self.app.render()
        direction = self.app.white_bottom
        self.app.flip_btn.invoke()
        self.assertEqual(self.app.white_bottom, not direction)
        filename = Path(self.folder.name)/"export.pgn"
        with patch("app.filedialog.asksaveasfilename", return_value=str(filename)):
            self.app.export_btn.invoke()
        self.assertIn("1. e4 e5", filename.read_text(encoding="utf-8"))
        self.app.undo_btn.invoke()
        self.assertEqual(self.app.game.board.fen(), chess.STARTING_FEN)

    def test_resign_icon_and_legacy_time_do_not_override_elo_budget(self):
        self.app.started = True
        self.app.render()
        with patch("app.messagebox.askyesno", return_value=True):
            self.app.resign_btn.invoke()
        self.assertEqual(self.app.game.result, "0-1")
        self.app.new_game()
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.difficulty.set(PROFILES["2400"].label)
        self.app.maybe_search()
        self.assertEqual(self.app.engine.calls[-1][0][1], thinking_time(PROFILES["2400"]))
        self.app.save()
        data = json.loads((Path(self.folder.name)/"game.json").read_text(encoding="utf-8"))
        self.assertNotIn("seconds", data)

    def test_menu_routes_modes_and_pauses_pending_reply(self):
        self.app.started = True
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.maybe_search()
        old_token = self.app.token
        self.app.show_menu()
        self.assertFalse(self.app.busy)
        self.assertNotEqual(self.app.token, old_token)
        self.app.engine.events.put(("move", old_token, chess.Move.from_uci("e7e5"), {"difficulty": "1100"}))

        self.app.mode_buttons[1].invoke()
        self.assertIs(self.app.page, self.app.endgame.frame)
        self.app.show_menu()
        self.app.mode_buttons[2].invoke()
        self.assertIs(self.app.page, self.app.replay.frame)
        self.app._poll()
        self.app.replay.back.invoke()
        self.assertIs(self.app.page, self.app.menu_page)
        self.assertEqual(len(self.app.engine.calls), 1)
        self.assertEqual(self.app.game.board.ply(), 1)

        self.app.play_menu_btn.invoke()
        self.assertIs(self.app.page, self.app.play_page)
        self.assertEqual(len(self.app.engine.calls), 2)
        self.assertTrue(self.app.busy)
        self.assertEqual(self.app.game.board.peek().uci(), "e2e4")

    def test_analysis_and_puzzle_text_keep_board_geometry_stable(self):
        self.root.attributes("-alpha", 0)
        self.root.deiconify()
        self.root.geometry(f"{self.app.px(920)}x{self.app.px(660)}")

        def board_view(page):
            self.root.update_idletasks()
            self.assertGreater(page.canvas.winfo_width(), 1)
            return page.canvas.winfo_width(), page.canvas.winfo_height(), page.cell, page.origin

        report = self.review(self.app.game.board, "e2e4")
        self.app.game.move(chess.Move.from_uci("e2e4"))
        self.app.render()
        before = board_view(self.app)
        squares_and_pieces = self.app.canvas.find_withtag("position")
        self.app.reviews["1"] = dict(report, opportunity="對手露出破綻，可以趁機調動棋子並壓縮對手的活動空間。" * 2)
        self.app.render()
        self.assertEqual(board_view(self.app), before)
        self.assertEqual(self.app.canvas.find_withtag("position"), squares_and_pieces)
        self.assertEqual(self.badge_text(), ["★"])

        self.app.show_menu()
        self.app.show_replay()
        replay = self.app.replay
        replay.play(chess.Move.from_uci("e2e4"))
        before = board_view(replay)
        replay.main_scores[1] = dict(report, line="e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O " * 3)
        replay.draw_board()
        self.assertEqual(board_view(replay), before)

        self.app.show_menu()
        endgame = self.app.endgame
        endgame.puzzle = Puzzle("mate", *PUZZLE_SEEDS["mate"][0])
        endgame.retry()
        self.app.show_endgame()
        before = board_view(endgame)
        endgame.puzzle = Puzzle("trade", *PUZZLE_SEEDS["trade"][0])
        endgame.retry()
        self.assertEqual(board_view(endgame), before)
        previous_fen = endgame.board.fen()
        with patch.object(endgame, "work"):
            endgame.new_puzzle()
        self.assertEqual(endgame.board.fen(), previous_fen)
        self.root.geometry(f"{self.app.px(1040)}x{self.app.px(750)}")
        self.root.update()
        self.assertNotEqual(board_view(endgame), before)

    def test_replay_import_only_replaces_the_current_main_line_after_confirmation(self):
        self.app.show_menu()
        self.app.mode_buttons[2].invoke()
        replay = self.app.replay
        replay.play(chess.Move.from_uci("d2d4"))
        pgn = Path(self.folder.name)/"test.pgn"
        pgn.write_text('[White "A"]\n\n1. e4 e5 *\n', encoding="utf-8-sig")
        with patch("replay_ui.filedialog.askopenfilename", return_value=str(pgn)):
            with patch("replay_ui.messagebox.askyesno", return_value=False):
                replay.import_pgn()
            self.assertEqual(replay.game.main[0].uci(), "d2d4")
            with patch("replay_ui.messagebox.askyesno", return_value=True):
                replay.import_pgn()
            self.assertEqual([move.uci() for move in replay.game.main], ["e2e4", "e7e5"])
            pgn.write_text("invalid input", encoding="utf-8")
            with patch("replay_ui.messagebox.showerror") as error:
                replay.import_pgn()
                error.assert_called_once()
            self.assertEqual(len(replay.game.main), 2)

    def test_replay_hint_is_an_optional_knight_arrow_for_the_displayed_position(self):
        self.app.show_menu()
        self.app.mode_buttons[2].invoke()
        replay = self.app.replay
        self.assertFalse(replay.show_hint)
        replay.hint_button.invoke()
        args, options = self.app.engine.calls[-1]
        self.assertTrue(options["hint"])
        self.assertFalse(options["reply"])
        token = self.app.token
        self.app.engine.events.put(("hint", token, chess.Move.from_uci("g1f3")))
        self.app.engine.events.put(("done", token))
        self.app._poll()
        replay.cell = 64
        with patch.object(replay.canvas, "winfo_width", return_value=672), patch.object(replay.canvas, "winfo_height", return_value=672):
            replay.draw_board()
            arrow = replay.canvas.find_withtag("best-arrow")[-1]
            x, y, bend_x, bend_y, end_x, end_y = replay.canvas.coords(arrow)
            self.assertEqual(x, bend_x)
            self.assertEqual(bend_y, end_y)
            self.assertAlmostEqual(end_x, x-replay.cell)
            self.assertLess(bend_y, y)
            replay.flip()
            flipped_arrow = replay.canvas.find_withtag("best-arrow")[-1]
            self.assertNotEqual(replay.canvas.coords(flipped_arrow)[-2:], [end_x, end_y])
        replay.play(chess.Move.from_uci("e2e4"))
        self.assertFalse(replay.canvas.find_withtag("best-arrow"))
        replay.hint_button.invoke()
        self.assertFalse(replay.show_hint)
        self.assertFalse(replay.canvas.find_withtag("best-arrow"))


if __name__ == "__main__":
    unittest.main()
