"""Interactive replay workspace. Stockfish evaluates moves but never plays here."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import chess
from board_ui import MOVE_BADGES, draw_badge, draw_best_arrow, draw_position
from desktop_ui import BG, PANEL, MUTED, ACCENT, FONT, icon_button
from game import square_at
from replay import ReplayGame, read_pgn


class ReplayPage:
    def __init__(self, app, asset_root):
        self.app = app
        self.frame = tk.Frame(app.root, bg=BG)
        self.path = app.save_dir / "replay.json"
        self.game = ReplayGame()
        self.main_scores = {}
        self.branch_scores = {}
        self.show_hint = False
        self.hints = {}
        self.job = None
        self.analysis_error = False
        self.selected = None
        self.white_bottom = True
        self.cell, self.origin = 1, (0, 0)
        self._build(asset_root)
        self.restore()

    def _build(self, asset_root):
        app = self.app
        px = app.px
        body = tk.Frame(self.frame, bg=BG)
        body.pack(fill="both", expand=True, padx=px(22), pady=px(16))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=65, minsize=px(490))
        body.grid_columnconfigure(1, weight=35, minsize=px(310))

        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, px(20)))
        top = tk.Frame(left, bg=BG)
        top.pack(fill="x", padx=px(22))
        self.back = app.button(top, "‹ 主選單", app.show_menu)
        self.back.pack(side="left")
        app.label(top, "棋局復盤", font=(FONT, 15, "bold")).pack(side="left", padx=px(12))
        self.turn_label = app.label(top, "", fg=MUTED)
        self.turn_label.pack(side="right")

        detail = tk.Frame(left, bg=PANEL, padx=px(12), pady=px(8))
        detail.pack(side="bottom", fill="x", padx=px(22))
        self.grade_label = app.label(detail, "", bg=PANEL, anchor="w", font=(FONT, 12, "bold"))
        self.grade_label.pack(fill="x")
        self.score_label = app.label(detail, "", bg=PANEL, fg=MUTED, anchor="w", justify="left", font=(FONT, 10))
        self.score_label.pack(fill="x", pady=(px(3), 0))
        self.line_label = app.label(detail, "", bg=PANEL, fg=MUTED, anchor="w", justify="left", font=(FONT, 9))
        self.line_label.pack(fill="x", pady=(px(2), 0))
        def fit_detail(event):
            wrap = max(px(160), event.width-px(24))
            self.score_label.configure(wraplength=wrap)
            self.line_label.configure(wraplength=wrap)
        detail.bind("<Configure>", fit_detail)

        self.canvas = tk.Canvas(left, bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw_board())
        self.canvas.bind("<Button-1>", self.click_board)

        side = tk.Frame(body, bg=PANEL, padx=px(14), pady=px(14))
        side.grid(row=0, column=1, sticky="nsew")
        app.label(side, "主線棋譜", bg=PANEL, font=(FONT, 16, "bold")).pack(anchor="w")
        self.progress = app.label(side, "", bg=PANEL, fg=MUTED, anchor="w", font=(FONT, 9))
        self.progress.pack(fill="x", pady=(px(4), px(10)))

        controls = tk.Frame(side, bg=PANEL)
        controls.pack(side="bottom", fill="x", pady=(px(12), 0))
        controls.grid_columnconfigure((0, 1, 2), weight=1, uniform="replay_controls")
        actions = (("upload", "↑", "匯入 PGN", self.import_pgn),
                   ("download", "↓", "匯出主線", self.export_pgn),
                   ("trash", "×", "清空棋譜", self.clear),
                   ("undo", "↶", "悔棋", self.undo),
                   ("flip", "⇄", "翻轉棋盤", self.flip),
                   ("last", "⇥", "回主線末端", self.home_line))
        self.toolbar_buttons = []
        for i, (name, glyph, label, command) in enumerate(actions):
            button = icon_button(app, controls, name, glyph, label, command, asset_root)
            button.grid(row=i//3, column=i%3, sticky="ew", padx=px(2), pady=px(2))
            self.toolbar_buttons.append(button)
        self.undo_button = self.toolbar_buttons[3]
        self.latest_button = self.toolbar_buttons[5]
        self.hint_button = icon_button(app, controls, "hint", "↗", "顯示最佳走法箭頭", self.toggle_hint, asset_root)
        self.hint_button.grid(row=0, column=3, rowspan=2, sticky="nsew", padx=(px(8), 0), pady=px(2))
        self.toolbar_buttons.append(self.hint_button)

        self.branch_panel = tk.Frame(side, bg=PANEL)
        branch_header = tk.Frame(self.branch_panel, bg=PANEL)
        branch_header.pack(fill="x", pady=(px(5), px(3)))
        app.label(branch_header, "暫時分支", bg=PANEL, fg=ACCENT, font=(FONT, 11, "bold")).pack(side="left")
        self.end_branch_button = app.button(branch_header, "結束試走", self.end_branch)
        self.end_branch_button.pack(side="right")
        self.branch_tree = self._make_tree(self.branch_panel, "branch", height=4)
        self.main_tree = self._make_tree(side, "main", height=9)

    def _make_tree(self, parent, line, height):
        frame = tk.Frame(parent, bg=PANEL)
        frame.pack(fill="both", expand=line == "main")
        tree = ttk.Treeview(frame, columns=("number", "side", "move"), show="headings", selectmode="browse", height=height)
        for col, title, width in (("number", "步數", 55), ("side", "棋色", 61), ("move", "走法", 116)):
            tree.heading(col, text=title)
            tree.column(col, width=self.app.px(width), minwidth=self.app.px(45), anchor="center", stretch=col == "move")
        tree.tag_configure("even", background="#20303f")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        def select(event):
            row = tree.identify_row(event.y) if event.type == tk.EventType.ButtonRelease else tree.focus()
            if row:
                self.select(line, int(row))
        tree.bind("<ButtonRelease-1>", select)
        tree.bind("<KeyRelease>", lambda event: select(event) if event.keysym in ("Up", "Down", "Home", "End", "Return", "space") else None)
        return tree

    def restore(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.game = read_pgn(data["pgn"], allow_empty=True)[0]
            board = self.game.start.copy(stack=False)
            scores = data.get("scores", {})
            if isinstance(scores, dict):
                for index, move in enumerate(self.game.main, 1):
                    score = scores.get(str(index))
                    if (isinstance(score, dict) and score.get("played_uci") == move.uci()
                            and score.get("position") == board.fen()
                            and all(isinstance(score.get(k), str) for k in ("grade", "before", "after", "best_san", "line", "played_san"))):
                        self.main_scores[index] = score
                    board.push(move)
        except (OSError, KeyError, TypeError, ValueError):
            pass

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps({"pgn": self.game.pgn(), "scores": self.main_scores}, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.path)
        except OSError as error:
            messagebox.showerror("無法儲存復盤", str(error), parent=self.app.root)

    def _cancel(self):
        self.app.invalidate()
        self.job = None

    def enter(self):
        self.analysis_error = False
        self.refresh()
        self.back.focus_set()
        self.analyse_next()

    def leave(self):
        self._cancel()
        self.game.goto_main(len(self.game.main))
        self.branch_scores.clear()
        self.selected = None

    def select(self, line, index):
        if line == "main":
            if self.game.branch:
                self._cancel()
                self.branch_scores.clear()
            self.game.goto_main(index)
        else:
            self.game.goto_branch(index)
        self.selected = None
        self.refresh()
        self.analyse_next()

    def home_line(self):
        self.select("main", len(self.game.main))

    def end_branch(self):
        self.select("main", self.game.cursor)

    def flip(self):
        self.white_bottom = not self.white_bottom
        self.draw_board()

    def play(self, move):
        if self.game.branch and self.game.branch_cursor < len(self.game.branch):
            if move != self.game.branch[self.game.branch_cursor]:
                self._cancel()
                self._trim_branch_scores(self.game.branch_cursor)
        changed = self.game.play(move)
        if changed == "main":
            self.save()
        self.selected = None
        self.refresh()
        self.analyse_next()

    def _trim_branch_scores(self, length):
        self.branch_scores = {index: score for index, score in self.branch_scores.items() if index <= length}

    def undo(self):
        if not self.game.can_undo:
            return
        self._cancel()
        changed = self.game.undo()
        if changed == "main":
            self.main_scores.pop(len(self.game.main)+1, None)
            self.save()
        else:
            self._trim_branch_scores(len(self.game.branch))
        self.selected = None
        self.refresh()
        self.analyse_next()

    def current_step(self):
        if self.game.branch:
            return "branch", self.game.branch_cursor
        return "main", self.game.cursor

    def current_score(self):
        line, index = self.current_step()
        return (self.branch_scores if line == "branch" else self.main_scores).get(index)

    def hint_key(self):
        return self.game.start.fen(), tuple(self.game.board.move_stack)

    def best_move(self, key):
        board = self.game.board
        line, index = self.current_step()
        scores = self.branch_scores if line == "branch" else self.main_scores
        next_score = scores.get(index+1)
        if next_score and next_score.get("position") == board.fen():
            try:
                return board.parse_uci(next_score["best_uci"])
            except (KeyError, ValueError):
                pass
        return self.hints.get(key)

    def toggle_hint(self):
        self.show_hint = not self.show_hint
        if self.show_hint:
            self.hint_button.configure(bg="#355e49", activebackground="#427457", relief="sunken")
            self.hint_button.tooltip.text = "隱藏最佳走法箭頭（目前開啟）"
            key = self.hint_key()
            if self.hints.get(key) is None:
                self.hints.pop(key, None)
        else:
            self.hint_button.configure(bg="#293b4b", activebackground="#3a5265", relief="flat")
            self.hint_button.tooltip.text = "顯示最佳走法箭頭（目前關閉）"
            if self.job and self.job[0] == "hint":
                self._cancel()
        self.draw_board()
        self.analyse_next()

    def analyse_next(self):
        if (self.app.page is not self.frame or self.job or not self.app.ready
                or self.app.error or self.analysis_error):
            return
        line, index = self.current_step()
        if index and self.current_score() is None:
            job = line, index
        else:
            if self.show_hint and not self.game.board.is_game_over():
                key = self.hint_key()
                if key not in self.hints and self.best_move(key) is None:
                    self.job = "hint", key
                    self.app.engine.search(self.game.board, .8, self.app.token, reply=False, hint=True)
                    return
            job = next((("main", i) for i in range(1, len(self.game.main)+1) if i not in self.main_scores), None)
            if not job:
                job = next((("branch", i) for i in range(1, len(self.game.branch)+1) if i not in self.branch_scores), None)
        if job:
            self.job = job
            board = self.game.position(*job)
            self.app.engine.search(board, 0, self.app.token, review_ply=board.ply(), reply=False)

    def engine_event(self, event):
        kind = event[0]
        if kind in ("ready", "fatal"):
            self.refresh_feedback()
            self.analyse_next()
            return
        if not self.job or event[1] != self.app.token:
            return
        if kind == "hint":
            self.hints[self.job[1]] = event[2]
            self.draw_board()
            return
        if kind == "review":
            line, index = self.job
            scores = self.main_scores if line == "main" else self.branch_scores
            scores[index] = event[2]
            if line == "main":
                self.save()
            self.draw_board()
        elif kind in ("done", "error"):
            hint_job = self.job[0] == "hint"
            if hint_job and kind == "error":
                self.hints[self.job[1]] = None
            self.job = None
            self.analysis_error = kind == "error" and not hint_job
            self.refresh_feedback()
            self.analyse_next()

    def draw_board(self):
        board = self.game.board
        self.cell, self.origin = draw_position(self.canvas, board, self.white_bottom, self.selected)
        if self.show_hint and not board.is_game_over():
            move = self.best_move(self.hint_key())
            if move and move in board.legal_moves:
                draw_best_arrow(self.canvas, board, move, self.white_bottom, self.cell, self.origin)
        score = self.current_score()
        if score and board.move_stack:
            draw_badge(self.canvas, board.peek().to_square, self.white_bottom, self.cell, self.origin,
                       board.ply(), MOVE_BADGES.get(score["grade"], MOVE_BADGES["待確認"]))
        self.refresh_feedback()

    def refresh_feedback(self):
        board = self.game.board
        if board.is_checkmate():
            status = "將死 · " + ("黑棋勝" if board.turn else "白棋勝")
        elif board.is_stalemate():
            status = "逼和"
        else:
            status = ("輪到白棋" if board.turn else "輪到黑棋") + (" · 將軍" if board.is_check() else "")
        self.turn_label.configure(text=status)
        first_is_white = self.game.start.turn
        white_total = (len(self.game.main) + int(first_is_white)) // 2
        white_scored = sum(bool(index % 2) == first_is_white for index in self.main_scores)
        self.progress.configure(text=f"已評 白棋 {white_scored}/{white_total} · 黑棋 {len(self.main_scores)-white_scored}/{len(self.game.main)-white_total}")
        score = self.current_score()
        if score:
            symbol, color, _ = MOVE_BADGES.get(score["grade"], MOVE_BADGES["待確認"])
            side = "黑棋" if board.turn else "白棋"
            label = "精彩（Brilliant）" if score["grade"] == "Brilliant" else score["grade"]
            self.grade_label.configure(text=f"{symbol}  {side} {score['played_san']} · {label}", fg=color)
            loss = score.get("loss_cp")
            loss_text = f"  ·  失分 {loss/100:.2f} 兵" if isinstance(loss, int) else ""
            self.score_label.configure(text=f"實際 {score['after']}  ·  首選 {score['before']}{loss_text}（以走棋方為準）")
            self.line_label.configure(text=f"較佳路線  {score['line'] or score['best_san']}")
        else:
            index = self.current_step()[1]
            if self.app.error or self.analysis_error:
                status = "暫時無法評分"
            elif index:
                status = "評分中…"
            else:
                status = "起始局面"
            self.grade_label.configure(text=status, fg=MUTED)
            self.score_label.configure(text="點棋譜上的任一步即可回看，也可試走其他走法。")
            self.line_label.configure(text="白黑雙方都由你走棋。")

    def refresh(self):
        game = self.game
        if self.job and self.job[0] == "hint" and self.job[1] != self.hint_key():
            self._cancel()
        self._fill_tree(self.main_tree, game.start.copy(stack=False), game.main, game.cursor, start=True)
        if game.branch:
            self.branch_panel.pack(side="bottom", fill="x", before=self.main_tree.master, pady=(self.app.px(5), 0))
            self._fill_tree(self.branch_tree, game.position("main", game.cursor), game.branch, game.branch_cursor)
        else:
            self.branch_panel.pack_forget()
        self.undo_button.configure(state="normal" if game.can_undo else "disabled")
        self.latest_button.configure(state="normal" if game.branch or game.cursor < len(game.main) else "disabled")
        self.draw_board()

    def _fill_tree(self, tree, board, moves, index, start=False):
        tree.delete(*tree.get_children())
        if start:
            tree.insert("", "end", iid="0", values=("—", "", "起始局面"))
        for i, move in enumerate(moves, 1):
            number = f"{board.fullmove_number}{'.' if board.turn else '…'}"
            tree.insert("", "end", iid=str(i), values=(number, "白棋" if board.turn else "黑棋", board.san(move)),
                        tags=("even",) if i % 2 == 0 else ())
            board.push(move)
        if start or index:
            tree.selection_set(str(index))
            tree.focus(str(index))
            tree.see(str(index))

    def click_board(self, event):
        board = self.game.board
        x, y = self.origin
        square = square_at((event.x-x)//self.cell, (event.y-y)//self.cell, self.white_bottom)
        if square is not None and self.selected is not None:
            moves = [move for move in board.legal_moves if move.from_square == self.selected and move.to_square == square]
            if moves:
                move = self.app.choose_promotion(moves) if moves[0].promotion else moves[0]
                if move is not None:
                    self.play(move)
                return
        self.selected = square if square is not None and square != self.selected and board.color_at(square) == board.turn else None
        self.draw_board()

    def _replace_game(self, game):
        self._cancel()
        self.game = game
        self.main_scores.clear()
        self.branch_scores.clear()
        self.hints.clear()
        self.selected = None
        self.analysis_error = False
        self.save()
        self.refresh()
        self.analyse_next()

    def clear(self):
        if (self.game.main or self.game.headers) and messagebox.askyesno(
                "清空棋譜", "確定清空目前的主線棋譜與評分？", parent=self.app.root):
            self._replace_game(ReplayGame())

    def import_pgn(self):
        name = filedialog.askopenfilename(parent=self.app.root, title="匯入 PGN 棋譜",
                                          filetypes=[("PGN 棋譜", "*.pgn"), ("所有檔案", "*.*")])
        if not name:
            return
        try:
            contents = Path(name).read_bytes()
            try:
                text = contents.decode("utf-16" if contents.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
            except UnicodeDecodeError:
                text = contents.decode("cp1252", errors="replace")
            games = read_pgn(text)
        except (OSError, ValueError) as error:
            messagebox.showerror("無法匯入棋譜", str(error), parent=self.app.root)
            return
        game = games[0] if len(games) == 1 else self.choose_game(games)
        if game is not None and ((not self.game.main and not self.game.headers) or messagebox.askyesno(
                "匯入 PGN", "要以匯入的棋局取代目前的主線嗎？", parent=self.app.root)):
            self._replace_game(game)

    def choose_game(self, games):
        dialog = tk.Toplevel(self.app.root)
        dialog.title("選擇要匯入的棋局")
        dialog.transient(self.app.root)
        dialog.configure(bg=PANEL, padx=16, pady=16)
        games_list = tk.Listbox(dialog, width=56, height=min(len(games), 12), exportselection=False)
        games_list.pack(fill="both", expand=True)
        for i, game in enumerate(games, 1):
            games_list.insert("end", f"{i}. {game.headers.get('White', '?')} vs {game.headers.get('Black', '?')}  ({len(game.main)} 步)")
        games_list.selection_set(0)
        picked = []
        def confirm(_event=None):
            choice = games_list.curselection()
            if choice:
                picked.append(games[choice[0]])
                dialog.destroy()
        self.app.button(dialog, "匯入選取棋局", confirm, primary=True).pack(fill="x", pady=(10, 0))
        games_list.bind("<Double-Button-1>", confirm)
        games_list.bind("<Return>", confirm)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()
        games_list.focus_set()
        self.app.root.wait_window(dialog)
        return picked[0] if picked else None

    def export_pgn(self):
        name = filedialog.asksaveasfilename(parent=self.app.root, title="匯出主線棋譜", initialfile="replay.pgn",
                                            defaultextension=".pgn", filetypes=[("PGN 棋譜", "*.pgn")])
        if name:
            try:
                Path(name).write_text(self.game.pgn(), encoding="utf-8")
            except OSError as error:
                messagebox.showerror("無法匯出棋譜", str(error), parent=self.app.root)
