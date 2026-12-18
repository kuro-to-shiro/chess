"""Offline Windows chess desktop application."""
import ctypes
import json
import os
from pathlib import Path
import queue
import sys
import time
import tkinter as tk
from tkinter import messagebox, filedialog
import chess
from game import Game, square_at
from engine_service import EngineService, resource_path
from training import DIFFICULTIES, PROFILES, DEFAULT_DIFFICULTY, thinking_time
from desktop_ui import build_layout, show_setup
from desk_theme import BG, PANEL, TEXT, MUTED, ACCENT, CONTROL, HOVER, FONT, DeskArt, DeskHeader, MainMenu
from music import MusicPlayer

from board_ui import MOVE_BADGES, draw_position, draw_badge
from endgame_ui import EndgamePage
from replay_ui import ReplayPage
from guide_ui import GuidePage, LESSONS

SAVE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChessDesk"
BADGE_LEGEND = "!! 精彩   ★ 最佳   ✓ 很好   ○ 尚可   ?! 不精確   ? 失誤   ?? 嚴重失誤"


class ChessApp:
    def __init__(self, root, save_dir=SAVE_DIR):
        self.root = root
        self.save_dir = save_dir
        self.page = None
        self.game = Game()
        self.started = False
        self.white_bottom = True
        self.selected = None
        self.token = 0
        self.busy = False
        self.phase = "think"
        self.reviews = {}
        self.opportunities = {}
        self.shown_review = None
        self.setup_dialog = None
        self.claim_btn = None
        self.closed = False
        self.ready = False
        self.error = None
        self.engine_name = "Stockfish"
        self.search_started = 0
        self.cell = 64
        self.origin = (32, 32)
        self.side = tk.StringVar(value="white")
        self.difficulty = tk.StringVar(value=PROFILES[DEFAULT_DIFFICULTY].label)
        self.status = tk.StringVar(value="選擇棋色，開始你的對局")
        self.detail = tk.StringVar(value="白棋先行。點選棋子，再點選要走的格子。")
        self.engine_text = tk.StringVar(value="正在載入棋引擎…")
        self.last_search = tk.StringVar(value="選擇適合你的訓練難度")
        self.review_title = tk.StringVar(value="每一步，學會更多")
        self.review_body = tk.StringVar(value="走棋後會自動分析，顯示評價、局面損失與較佳路線。")
        self.review_scores = tk.StringVar(value="")
        self.review_line = tk.StringVar(value="")
        self.review_chance = tk.StringVar(value="對手留下的機會會等你回應後才揭示。")
        self.review_stats = tk.StringVar(value="尚無走步評價")
        root.title("Chess Desk 2.3｜國際象棋教練")
        self.ui_scale = max(1, min(2.5, root.winfo_fpixels("1i")/96))
        root.tk.call("tk", "scaling", 4/3*self.ui_scale)
        root.geometry(f"{min(self.px(1280), root.winfo_screenwidth()-self.px(40))}x{min(self.px(900), root.winfo_screenheight()-self.px(60))}")
        root.minsize(self.px(920), self.px(660))
        root.configure(bg=BG)
        try:
            root.iconbitmap(str(resource_path("assets/chess.ico")))
        except tk.TclError:
            pass
        self._build()
        self._restore()
        self.engine = EngineService()
        root.after(80, self._poll)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda _: self._deselect())
        self.show_menu()

    def label(self, parent, text=None, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=kw.pop("fg", TEXT),
                        font=kw.pop("font", (FONT, 11)), **kw)

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, font=(FONT, 11, "bold"),
                         bg=ACCENT if primary else CONTROL, fg=BG if primary else TEXT,
                         activebackground="#e5ca95" if primary else HOVER,
                         activeforeground=BG if primary else TEXT,
                         disabledforeground="#989879", bd=0, relief="flat",
                         cursor="hand2", padx=self.px(12), pady=self.px(8), takefocus=True)

    def px(self, value):
        return max(1, round(value*self.ui_scale))

    def _build(self):
        self.art = DeskArt(resource_path("assets/desk.png"))
        self.music = MusicPlayer(self.save_dir)
        self.header = DeskHeader(self)
        self.play_page = tk.Frame(self.root, bg=BG)
        build_layout(self, resource_path("assets"))
        self.endgame = EndgamePage(self)
        self.replay = ReplayPage(self, resource_path("assets"))
        self.menu_page = MainMenu(self)
        self.mode_buttons = self.menu_page.cards
        self.guide = GuidePage(self)
        self.play_menu_btn = self.mode_buttons[0]
        self.sections = {self.menu_page: "MAIN MENU", self.play_page: "PLAY", self.guide.frame: "HOW TO PLAY",
                         self.endgame.frame: "ENDGAMES", self.replay.frame: "GAME REVIEW"}

    def _show_page(self, page):
        if self.page is page:
            return
        if self.page is self.guide.frame:
            self.guide.leave()
        if self.page is not None:
            self.page.pack_forget()
        self.page = page
        self.header.section.configure(text="CHESS DESK / " + self.sections[page])
        page.pack(fill="both", expand=True)

    def show_menu(self):
        if self.page is self.play_page:
            self.invalidate()
            self.save()
        elif self.page is self.replay.frame:
            self.replay.leave()
        elif self.page is self.endgame.frame:
            self.endgame.leave()
        self._show_page(self.menu_page)
        self.play_menu_btn.focus_set()

    def show_play(self):
        self._show_page(self.play_page)
        self.render()
        self.maybe_search()
        self.start_btn.focus_set()

    def show_replay(self):
        self._show_page(self.replay.frame)
        self.replay.enter()

    def show_endgame(self):
        self._show_page(self.endgame.frame)
        self.endgame.enter()

    def show_guide(self):
        self._show_page(self.guide.frame)
        self.guide.enter()

    def play_shortcut(self, action):
        if self.page is self.play_page:
            action()
            return "break"

    def open_setup(self):
        show_setup(self)

    def _restore(self):
        try:
            data = json.loads((self.save_dir / "game.json").read_text(encoding="utf-8"))
            self.game = Game.from_dict(data["game"])
            self.started = bool(data.get("started", True))
            self.white_bottom = self.game.human
            self.side.set("white" if self.game.human else "black")
            key = data.get("difficulty", DEFAULT_DIFFICULTY)
            self.difficulty.set(PROFILES.get(key, PROFILES[DEFAULT_DIFFICULTY]).label)
            self.reviews = self.valid_reports(data.get("reviews", {}), self.game.human)
            self.opportunities = self.valid_reports(data.get("opportunities", {}), not self.game.human)
            if self.reviews:
                self.show_review(max(int(p) for p in self.reviews))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def save(self):
        try:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            path = self.save_dir / "game.json"
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps({"game": self.game.to_dict(), "started": self.started,
                                        "difficulty": self.profile().key,
                                        "reviews": self.reviews, "opportunities": self.opportunities,
                                        "version": 3}, ensure_ascii=False), encoding="utf-8")
            temp.replace(path)
        except OSError:
            self.detail.set("無法自動儲存；可使用「匯出棋譜」保留對局。")

    def invalidate(self):
        self.token += 1
        self.engine.cancel()
        self.busy = False
        self.selected = None

    def profile(self):
        return next((d for d in DIFFICULTIES if d.label == self.difficulty.get()), PROFILES[DEFAULT_DIFFICULTY])

    def change_difficulty(self, _event=None):
        self.last_search.set(self.profile().label + " · 下次電腦走棋生效")
        self.save()

    def valid_reports(self, reports, color):
        if not isinstance(reports, dict):
            return {}
        valid = {}
        board = self.game.board.root()
        for ply, move in enumerate(self.game.board.move_stack, 1):
            report = reports.get(str(ply))
            if (board.turn == color and isinstance(report, dict) and
                    report.get("position") == board.fen() and report.get("played_uci") == move.uci() and
                    all(isinstance(report.get(k), str) for k in
                        ("grade", "played_san", "before", "after", "explanation", "line", "best_san", "best_uci")) and
                    (report.get("loss_cp") is None or isinstance(report.get("loss_cp"), int))):
                valid[str(ply)] = report
            board.push(move)
        return valid

    def pending_review(self):
        board = self.game.board
        if board.move_stack and not board.turn == self.game.human and str(board.ply()) not in self.reviews:
            return board.ply()
        return None

    def show_review(self, ply):
        review = self.reviews.get(str(ply))
        if not review:
            return
        self.shown_review = ply
        prefix = f"{(ply+1)//2}.{'…' if not self.game.human else ''} {review['played_san']}"
        name = "精彩（Brilliant）" if review["grade"] == "Brilliant" else review["grade"]
        self.review_title.set(prefix + " · " + name)
        self.review_scores.set(f"最佳走法後：{review['before']}\n實際走法後：{review['after']}（以你為準）")
        self.review_body.set(review["explanation"])
        uci = review["best_uci"]
        self.review_line.set(f"首選：{review['best_san']}（{uci[:2]} → {uci[2:4]}）\n參考路線：" + review["line"])
        self.review_chance.set(review.get("opportunity", ""))
        self.update_review_stats()

    def update_review_stats(self):
        mistakes = sum(r["grade"] in ("失誤", "嚴重失誤", "錯失將殺") for r in self.reviews.values())
        brilliancies = sum(r["grade"] == "Brilliant" for r in self.reviews.values())
        self.review_stats.set(f"已評 {len(self.reviews)} 步 · 精彩 {brilliancies} 步 · 失誤 {mistakes} 步")

    def new_game(self, confirm=True):
        if confirm and self.started and self.game.board.move_stack and self.game.result == "*":
            if not messagebox.askyesno("開始新對局", "目前的對局將結束。要開始新的一盤嗎？", parent=self.root):
                return
        self.invalidate()
        self.game = Game(human=self.side.get() == "white")
        self.white_bottom = self.game.human
        self.started = True
        self.reviews.clear()
        self.opportunities.clear()
        self.shown_review = None
        self.review_title.set("每一步，學會更多")
        self.review_body.set("走棋後會自動評價；先試著自己找出對手的失誤。")
        self.review_scores.set("")
        self.review_line.set("")
        self.review_chance.set("對手留下的機會會等你回應後才揭示。")
        self.update_review_stats()
        self.last_search.set(self.profile().label)
        self.save()
        self.render()
        self.maybe_search()

    def maybe_search(self):
        if self.page is not self.play_page or not self.started or not self.ready or self.busy or self.error:
            return
        review_ply = self.pending_review()
        if review_ply is None and (self.game.result != "*" or self.game.human_turn):
            return
        claimable = self.game.result == "*" and not self.game.human_turn and self.game.board.can_claim_draw()
        if claimable and review_ply is None and self.game.claim_draw():
            self.save()
            self.render()
            return
        self.busy = True
        self.phase = "review" if review_ply is not None else "think"
        self.search_started = time.monotonic()
        self.engine.search(self.game.board, thinking_time(self.profile()), self.token,
                           difficulty=self.profile().key, review_ply=review_ply,
                           previous_ai=self.opportunities.get(str(self.game.board.ply()-1)),
                           reply=self.game.result == "*" and not self.game.human_turn and not claimable,
                           coach=True)
        self.render()

    def _poll(self):
        if self.closed:
            return
        try:
            while True:
                event = self.engine.events.get_nowait()
                kind = event[0]
                if kind == "ready":
                    self.ready = True
                    self.engine_name = event[1]
                    self.engine_text.set("● " + self.engine_name)
                    if self.page is self.play_page:
                        self.render()
                        self.maybe_search()
                    elif self.page is self.replay.frame:
                        self.replay.engine_event(event)
                elif self.page is self.replay.frame:
                    if kind == "fatal":
                        self._engine_error(event[-1])
                    self.replay.engine_event(event)
                elif kind == "move" and event[1] == self.token and self.busy:
                    self.busy = False
                    move, info = event[2:]
                    if move in self.game.board.legal_moves and not self.game.human_turn:
                        self.game.move(move)
                        if "opportunity" in info:
                            self.opportunities[str(self.game.board.ply())] = info["opportunity"]
                        label = PROFILES[info["difficulty"]].label
                        self.last_search.set(f"{label} · 搜尋 {info.get('depth', '—')} 層")
                        self.save()
                        self.render()
                    else:
                        self._engine_error("棋引擎沒有傳回合法走法。")
                elif kind == "phase" and event[1] == self.token and self.busy:
                    self.phase = event[2]
                    self.search_started = time.monotonic()
                    self.render()
                elif kind == "review" and event[1] == self.token and self.busy:
                    review = event[2]
                    self.reviews[str(review["ply"])] = review
                    self.show_review(review["ply"])
                    self.save()
                    self.render()
                elif kind == "done" and event[1] == self.token and self.busy:
                    self.busy = False
                    if self.game.result == "*" and not self.game.human_turn:
                        self.game.claim_draw()
                    self.save()
                    self.render()
                elif kind == "fatal" or (kind == "error" and event[1] == self.token):
                    self._engine_error(event[-1])
        except queue.Empty:
            pass
        self.header.sync()
        if self.page is self.endgame.frame:
            self.endgame.poll()
        self.root.after(80, self._poll)

    def _engine_error(self, text):
        self.busy = False
        self.error = text
        self.engine_text.set("棋引擎無法使用")
        if self.page is self.play_page:
            self.render()
            messagebox.showerror("棋引擎錯誤", "請關閉後重新開啟程式。\n\n" + text, parent=self.root)

    def render(self):
        human = "白棋" if self.game.human else "黑棋"
        ai = "黑棋" if self.game.human else "白棋"
        self.opponent.configure(text=f"電腦 · {self.profile().label} · {ai}")
        self.player.configure(text=f"你  ·  {human}")
        board = self.game.board
        if self.error:
            self.status.set("棋引擎無法使用，請重新開啟程式")
            self.detail.set(self.error)
        elif not self.started:
            self.status.set("選擇棋色，開始你的對局")
        elif self.game.result != "*":
            result = self.game.result
            self.status.set("和棋" if result == "1/2-1/2" else ("你贏了！" if (result == "1-0") == self.game.human else "電腦獲勝"))
            outcome = board.outcome()
            descriptions = {chess.Termination.CHECKMATE: "將死", chess.Termination.STALEMATE: "無子可動",
                            chess.Termination.INSUFFICIENT_MATERIAL: "子力不足",
                            chess.Termination.SEVENTYFIVE_MOVES: "七十五回合規則",
                            chess.Termination.FIVEFOLD_REPETITION: "五次重複局面"}
            self.detail.set(self.game.reason or descriptions.get(outcome.termination if outcome else None, "對局結束"))
        else:
            phase = "正在評估你的走法…" if self.phase == "review" else "電腦思考中…"
            self.status.set(phase if self.busy else ("輪到你了" if self.game.human_turn else "等待棋引擎…"))
            self.detail.set("將軍！請解除王的威脅。" if board.is_check() else "點選棋子，再點選目的地。圓點是合法走步，圓環表示可吃子。")
        self.undo_btn.configure(state="normal" if board.move_stack else "disabled")
        if self.claim_btn and self.claim_btn.winfo_exists():
            self.claim_btn.configure(state="normal" if self.started and self.game.human_turn and board.can_claim_draw() else "disabled")
        self.resign_btn.configure(state="normal" if self.started and self.game.result == "*" else "disabled")
        self.history.delete(*self.history.get_children())
        replay = board.root()
        rows = []
        for move in board.move_stack:
            san = replay.san(move)
            if replay.turn == chess.WHITE:
                rows.append([replay.fullmove_number, san, ""])
            elif rows:
                rows[-1][2] = san
            replay.push(move)
        for index, row in enumerate(rows):
            human_ply = 2*row[0]-(1 if self.game.human else 0)
            tag = "latest" if index == len(rows)-1 else "even" if index % 2 == 0 else "odd"
            self.history.insert("", "end", iid=str(human_ply), values=row, tags=(tag,))
        children = self.history.get_children()
        if children:
            self.history.see(children[-1])
        self.draw_board()

    def draw_board(self):
        self.cell, self.origin = draw_position(self.canvas, self.game.board, self.white_bottom, self.selected)
        self.draw_move_feedback()

    def draw_move_feedback(self):
        """Annotate only the latest human move, independent of sidebar history selection."""
        board = self.game.board
        ply = board.ply() - (0 if board.turn != self.game.human else 1)
        if ply <= board.root().ply() or not board.move_stack:
            self.board_feedback.configure(text="走棋後，評價會直接標在棋子右上方。", fg=MUTED)
            self.board_chance.configure(text=BADGE_LEGEND, fg=MUTED)
            return
        after = board.copy(stack=True)
        while after.ply() > ply:
            after.pop()
        move = after.peek()
        review = self.reviews.get(str(ply))
        if review and review.get("played_uci") != move.uci():
            review = None
        pending = self.busy and self.phase == "review" and self.pending_review() == ply
        if review:
            symbol, color, foreground = MOVE_BADGES.get(review["grade"], MOVE_BADGES["待確認"])
            loss = review.get("loss_cp")
            suffix = f" · 損失 {loss/100:.2f} 兵" if loss is not None and loss > 0 else ""
            name = "精彩（Brilliant）" if review["grade"] == "Brilliant" else review["grade"]
            self.board_feedback.configure(text=f"{symbol}  {name} · 你走了 {review['played_san']}{suffix}", fg=color)
            self.board_chance.configure(text=review.get("opportunity") or BADGE_LEGEND, fg=MUTED)
        elif pending:
            symbol, color, foreground = "…", "#6f8194", "#ffffff"
            self.board_feedback.configure(text="…  正在評估你剛才的走法", fg=MUTED)
            self.board_chance.configure(text="分析完成後會直接顯示符號與評價。", fg=MUTED)
        else:
            self.board_feedback.configure(text="這步尚無評價；之後的新走步會自動分析。", fg=MUTED)
            self.board_chance.configure(text="走棋評價會保留到你走下一步。", fg=MUTED)
            return
        # A captured piece must not leave its grade on the opponent that captured it.
        expected = after.piece_at(move.to_square)
        if expected is None or board.piece_at(move.to_square) != expected:
            return
        draw_badge(self.canvas, move.to_square, self.white_bottom, self.cell, self.origin,
                   ply, (symbol, color, foreground))

    def click_board(self, event):
        if not self.started or not self.game.human_turn or self.busy or not self.ready or self.error:
            return
        ox, oy = self.origin
        square = square_at((event.x-ox)//self.cell, (event.y-oy)//self.cell, self.white_bottom)
        if square is None:
            self._deselect()
            return
        board = self.game.board
        if self.selected is not None:
            moves = [m for m in board.legal_moves if m.from_square == self.selected and m.to_square == square]
            if moves:
                move = self.choose_promotion(moves) if moves[0].promotion else moves[0]
                if move is not None:
                    self.game.move(move)
                    self.selected = None
                    self.save()
                    self.render()
                    self.maybe_search()
                return
        piece = board.piece_at(square)
        self.selected = square if piece and piece.color == self.game.human and square != self.selected else None
        self.draw_board()

    def choose_promotion(self, moves):
        dialog = tk.Toplevel(self.root)
        dialog.title("兵的升變")
        dialog.configure(bg=PANEL, padx=22, pady=20)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        result = [None]
        self.label(dialog, "選擇升變棋子", bg=PANEL, font=(FONT, 14, "bold")).pack(pady=(0, 12))
        row = tk.Frame(dialog, bg=PANEL)
        row.pack()
        def choose(piece_type):
            result[0] = next(m for m in moves if m.promotion == piece_type)
            dialog.destroy()
        for kind, title in [(chess.QUEEN, "后"), (chess.ROOK, "車"), (chess.BISHOP, "象"), (chess.KNIGHT, "馬")]:
            self.button(row, title, lambda k=kind: choose(k)).pack(side="left", padx=4)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.update_idletasks()
        dialog.geometry(f"+{self.root.winfo_rootx()+250}+{self.root.winfo_rooty()+250}")
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result[0]

    def _deselect(self):
        if self.page is self.play_page:
            self.selected = None
            self.draw_board()
        elif self.page is self.replay.frame:
            self.replay.selected = None
            self.replay.draw_board()
        elif self.page is self.endgame.frame:
            self.endgame.selected = None
            self.endgame.draw_board()
        elif self.page is self.guide.frame:
            self.show_menu()

    def undo(self):
        if self.game.board.move_stack:
            self.invalidate()
            self.game.undo()
            self.reviews = {p: r for p, r in self.reviews.items() if int(p) <= self.game.board.ply()}
            self.opportunities = {p: r for p, r in self.opportunities.items() if int(p) <= self.game.board.ply()}
            if self.reviews:
                self.show_review(max(int(p) for p in self.reviews))
            else:
                self.shown_review = None
                self.review_title.set("已悔棋，試試另一個決定")
                self.review_body.set("走棋後會重新分析。")
                self.review_scores.set("")
                self.review_line.set("")
                self.review_chance.set("")
                self.update_review_stats()
            self.save()
            self.render()
            self.maybe_search()

    def flip(self):
        self.white_bottom = not self.white_bottom
        self.draw_board()

    def resign(self):
        if self.started and self.game.result == "*" and messagebox.askyesno("認輸", "確定要認輸嗎？", parent=self.root):
            self.invalidate()
            self.game.resign()
            self.save()
            self.render()

    def claim(self):
        if self.game.human_turn and self.game.claim_draw():
            self.invalidate()
            self.save()
            self.render()

    def export(self):
        filename = filedialog.asksaveasfilename(parent=self.root, title="匯出棋譜", defaultextension=".pgn",
                                               initialfile="chess-game.pgn", filetypes=[("PGN 棋譜", "*.pgn")])
        if filename:
            try:
                Path(filename).write_text(self.game.pgn(), encoding="utf-8")
                self.detail.set("棋譜已儲存：" + filename)
            except OSError as error:
                messagebox.showerror("無法儲存棋譜", str(error), parent=self.root)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.music.close()
        self.endgame.cancel_job()
        self.save()
        self.engine.close()
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)
        for button in (self.resign_btn, self.undo_btn, self.flip_btn, self.export_btn, self.start_btn, self.settings_btn,
                       *self.replay.toolbar_buttons):
            if hasattr(button, "tooltip"):
                button.tooltip.hide()
                button.tooltip.widget = None
            if getattr(button, "icon_images", None):
                button.configure(image="")
                for icon in button.icon_images:
                    # Release Tk image resources on their owning UI thread.
                    self.root.tk.call("image", "delete", icon.name)
                    icon.name = None
                button.icon_images.clear()
        self.root.destroy()


def check_music(app):
    """Opt-in network check using the same buttons and player as a game."""
    def wait_for(expected, volume):
        deadline = time.monotonic() + 35
        while app.music.state != expected or app.music.reported_volume != volume:
            app.root.update()
            if app.music.state in ("failed", "unavailable", "blocked", "stopped") or time.monotonic() > deadline:
                raise RuntimeError(f"Expected {expected} at {volume}%, got {app.music.state} at {app.music.reported_volume}%")
            time.sleep(.03)

    app.header.volume.set(12)
    app.header.button.invoke()
    try:
        wait_for("playing", 12)
        player = app.music.process
        app.show_play()
        app.header.volume.set(0)
        wait_for("playing", 0)
        app.header.button.invoke()
        wait_for("paused", 0)
        app.show_menu()
        app.show_replay()
        app.header.volume.set(8)
        wait_for("paused", 8)
        app.header.button.invoke()
        wait_for("playing", 8)
        app.show_menu()
        app.show_endgame()
        app.header.button.invoke()
        wait_for("paused", 8)
        if app.music.process is not player:
            raise RuntimeError("Player was replaced during navigation")
    finally:
        app.music.close()
        app.show_menu()
    if MusicPlayer(app.save_dir).volume != 8:
        raise RuntimeError("Saved music volume was not restored")


def self_test(report_path):
    """Packaged smoke check: Tk, bundled engine and a legal reply without UI."""
    import tempfile
    import random
    from training import make_review
    report = {"ok": False}
    try:
        with tempfile.TemporaryDirectory(prefix="chessdesk-test-") as folder:
            root = tk.Tk()
            root.withdraw()
            app = ChessApp(root, save_dir=Path(folder))
            root.update_idletasks()
            report["main_menu"] = app.page is app.menu_page and len(app.mode_buttons) == 3
            app.menu_page.guide_button.invoke()
            guide = app.guide
            report["guide"] = app.page is guide.frame
            for step in LESSONS:
                report["guide"] &= guide.lesson is step and guide.title.cget("text") == step.title
                if step.moves:
                    report["guide"] &= bool(guide.canvas.find_withtag("best-arrow"))
                guide.next_button.invoke()
            report["guide"] &= app.page is app.menu_page
            # The music test also enters the endgame page, which retains the current puzzle.
            endgame = app.endgame
            endgame.mode.set("五步內強制將殺")
            if "--test-music" in sys.argv:
                check_music(app)
                report["music_play_pause_resume"] = True
                report["music_volume_and_restore"] = True
            app.mode_buttons[1].invoke()

            def wait_for_endgame():
                deadline = time.monotonic() + 20
                while endgame.busy and time.monotonic() < deadline:
                    root.update()
                    time.sleep(.01)
                if endgame.busy:
                    raise RuntimeError("Endgame exercise timed out")

            for kind in ("mate", "trade"):
                if kind == "trade":
                    endgame.mode.set("有利換子")
                    endgame.new_puzzle()
                wait_for_endgame()
                if not (app.page is endgame.frame and endgame.puzzle and endgame.puzzle.kind == kind):
                    raise RuntimeError(f"Could not generate an endgame {kind} exercise")
                starting_pieces = len(endgame.board.piece_map())
                planned_moves = endgame.remaining
                for _ in range(planned_moves):
                    endgame.hint_button.invoke()
                    wait_for_endgame()
                    if not endgame.hint or not endgame.canvas.find_withtag("best-arrow"):
                        raise RuntimeError(f"Missing hint for endgame {kind}")
                    endgame.play(endgame.hint)
                    wait_for_endgame()
                    if endgame.solved:
                        break
                solved = endgame.solved and starting_pieces >= 5
                if kind == "trade":
                    solved &= planned_moves >= 2 and len(endgame.moves) >= 3
                endgame.retry_button.invoke()
                report[f"endgame_{kind}"] = solved and not endgame.solved and not endgame.moves
            report["endgame"] = report["endgame_mate"] and report["endgame_trade"]
            app.show_menu()
            report["main_menu"] &= app.page is app.menu_page
            app.mode_buttons[2].invoke()
            replay = app.replay
            replay.play(chess.Move.from_uci("e2e4"))
            replay.play(chess.Move.from_uci("e7e5"))
            replay.select("main", 1)
            replay.play(chess.Move.from_uci("c7c5"))
            report["replay"] = app.page is replay.frame and bool(replay.game.branch) and "c5" not in replay.game.pgn()
            replay.home_line()
            report["replay"] &= not replay.game.branch and replay.game.board.peek().uci() == "e7e5"
            report["replay_toolbar"] = len(replay.toolbar_buttons) == 7 and all(
                button.cget("image") and not button.cget("text") for button in replay.toolbar_buttons)
            replay.hints[replay.hint_key()] = chess.Move.from_uci("g1f3")
            replay.hint_button.invoke()
            report["hint_arrow"] = bool(replay.canvas.find_withtag("best-arrow"))
            replay.hint_button.invoke()
            report["hint_arrow"] &= not replay.canvas.find_withtag("best-arrow")
            app.show_menu()
            app.play_menu_btn.invoke()
            report["main_menu"] &= app.page is app.play_page
            report["tk"] = root.tk.call("info", "patchlevel")
            report["ui_initialized"] = True
            report["bundled_licenses"] = resource_path("licenses/Tcl.txt").is_file()
            report["notation_only"] = tuple(app.history["columns"]) == ("n", "w", "b") and not hasattr(app, "seconds")
            report["toolbar_icons"] = all(button.cget("image") for button in
                (app.resign_btn, app.undo_btn, app.flip_btn, app.export_btn))
            move = chess.Move.from_uci("e2e4")
            app.reviews["1"] = make_review(chess.Board(), move,
                {"pv": [move], "score": chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE)}, chess.engine.Cp(0))
            app.game.move(move)
            app.draw_board()
            symbols = app.canvas.find_withtag("move-grade-symbol")
            report["board_badge"] = bool(symbols) and app.canvas.itemcget(symbols[0], "text") == "★"
            app.reviews["1"]["grade"] = "Brilliant"
            app.draw_board()
            symbols = app.canvas.find_withtag("move-grade-symbol")
            report["brilliant_badge"] = bool(symbols) and app.canvas.itemcget(symbols[0], "text") == "!!"
            app.close()
            app.engine.thread.join(timeout=10)
        service = EngineService(rng=random.Random(5), review_seconds=.3)
        try:
            ready = service.events.get(timeout=15)
            if ready[0] != "ready":
                raise RuntimeError(str(ready))
            report["engine"] = ready[1]
            board = chess.Board()
            for move in ("f2f3", "e7e5", "g2g4"):
                board.push_uci(move)
            service.search(board, .1, 1, difficulty="800", review_ply=3, reply=False)
            while True:
                event = service.events.get(timeout=15)
                if event[0] in ("error", "fatal"):
                    raise RuntimeError(str(event))
                if event[0] == "review":
                    report["coach_grade"] = event[2]["grade"]
                if event[0] == "done":
                    break
            service.review_seconds = .8
            brilliant_board = chess.Board()
            for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "d6", "Nc3", "Bg4", "h3", "Bh5", "Nxe5"):
                brilliant_board.push_san(san)
            service.search(brilliant_board, .1, 3, review_ply=brilliant_board.ply(), reply=False)
            while True:
                event = service.events.get(timeout=15)
                if event[0] in ("error", "fatal"):
                    raise RuntimeError(str(event))
                if event[0] == "review":
                    report["brilliant_grade"] = event[2]["grade"]
                if event[0] == "done":
                    break
            board = chess.Board()
            board.push_uci("e2e4")
            service.search(board, .2, 2, difficulty="1400", coach=True)
            while True:
                event = service.events.get(timeout=15)
                if event[0] in ("error", "fatal"):
                    raise RuntimeError(str(event))
                if event[0] == "move":
                    report.update(move=event[2].uci(), difficulty=event[3]["difficulty"],
                                  levels=len(DIFFICULTIES),
                                  ok=event[2] in board.legal_moves and report["bundled_licenses"] and report["board_badge"] and
                                     report.get("coach_grade") == "嚴重失誤" and report["brilliant_badge"] and
                                     report.get("brilliant_grade") == "Brilliant" and report["notation_only"] and
                                     report["toolbar_icons"] and report["main_menu"] and report["guide"] and report["replay"] and
                                     report["replay_toolbar"] and report["hint_arrow"] and report["endgame"])
                    break
        finally:
            service.close()
            service.thread.join(timeout=10)
    except Exception as error:
        report["error"] = repr(error)
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test(sys.argv[sys.argv.index("--self-test")+1]))
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    root = tk.Tk()
    save_dir = Path(sys.argv[sys.argv.index("--data-dir")+1]) if "--data-dir" in sys.argv else SAVE_DIR
    app = ChessApp(root, save_dir=save_dir)
    root.mainloop()
