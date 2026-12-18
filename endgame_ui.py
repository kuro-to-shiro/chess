"""Interactive drills with independently generated and verified solutions."""
import queue
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk

import chess
from board_ui import draw_best_arrow, draw_position
from desktop_ui import ACCENT, BG, FONT, MUTED, PANEL, board_columns, wrap_to_width
from endgame import MIN_GAIN, SearchLimit, check_move, generate_puzzle, material, puzzle_hint
from game import square_at


class EndgamePage:
    MODES = {"隨機出題": "random", "五步內強制將殺": "mate", "有利換子": "trade"}

    def __init__(self, app):
        self.app = app
        self.frame = tk.Frame(app.root, bg=BG)
        self.puzzle = None
        self.board = chess.Board.empty()
        self.human = chess.WHITE
        self.selected = None
        self.hint = None
        self.remaining = 0
        self.solved = False
        self.busy = False
        self.moves = []
        self.results = queue.SimpleQueue()
        self.ticket = 0
        self.cancelled = Event()
        self.cell, self.origin = 1, (0, 0)
        self.mode = tk.StringVar(self.frame, value="隨機出題")
        self._build()

    def _build(self):
        app = self.app
        px = app.px
        left, side = board_columns(self.frame, app, 460, 280, 20)
        top = tk.Frame(left, bg=BG)
        top.pack(fill="x", padx=px(20), pady=(px(10), 0))
        app.button(top, "‹ 主選單", app.show_menu).pack(side="left")
        app.label(top, "殘局練習", font=(FONT, 15, "bold")).pack(side="left", padx=px(12))
        self.side_label = app.label(top, "", fg=ACCENT)
        self.side_label.pack(side="right")
        self.canvas = tk.Canvas(left, bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw_board())
        self.canvas.bind("<Button-1>", self.click_board)

        app.label(side, "題型", bg=PANEL, fg=MUTED).pack(anchor="w")
        choices = ttk.Combobox(side, textvariable=self.mode, values=tuple(self.MODES),
                               state="readonly", font=(FONT, 12), width=16)
        self.choices = choices
        choices.pack(fill="x", pady=(px(5), px(18)))
        choices.bind("<<ComboboxSelected>>", lambda _: self.new_puzzle())

        self.objective = app.label(side, "", bg=PANEL, font=(FONT, 20, "bold"), justify="left", anchor="w")
        self.objective.pack(fill="x", pady=(0, px(8)))
        self.instructions = app.label(side, "", bg=PANEL, fg=MUTED, justify="left", anchor="nw", height=4)
        self.instructions.pack(fill="x")

        feedback = tk.Frame(side, bg="#204d3c", padx=px(12), pady=px(10))
        feedback.pack(fill="x", pady=(px(18), px(12)))
        self.feedback = app.label(feedback, "", bg="#204d3c", font=(FONT, 12, "bold"),
                                  justify="left", anchor="nw", height=3)
        self.feedback.pack(fill="x")
        self.move_label = app.label(side, "", bg=PANEL, fg=MUTED, font=("Segoe UI", 11),
                                    justify="left", anchor="w")
        self.move_label.pack(fill="x")
        wrap_to_width(side, (self.instructions, px(44)), (self.objective, px(44)),
                      (self.move_label, px(44)), (self.feedback, px(68)))

        actions = tk.Frame(side, bg=PANEL)
        actions.pack(side="bottom", fill="x")
        actions.columnconfigure((0, 1), weight=1, uniform="endgame_actions")
        self.next_button = app.button(actions, "換一題", self.new_puzzle, primary=True)
        self.next_button.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(px(8), 0))
        self.hint_button = app.button(actions, "顯示提示", self.show_hint)
        self.hint_button.grid(row=0, column=0, sticky="ew", padx=(0, px(4)))
        self.retry_button = app.button(actions, "重試本題", self.retry)
        self.retry_button.grid(row=0, column=1, sticky="ew", padx=(px(4), 0))

    def enter(self):
        if self.puzzle is None:
            self.new_puzzle()
        else:
            self.render()

    def leave(self):
        was_busy = self.busy
        self.cancel_job()
        self.selected = None
        if was_busy and self.puzzle:
            self.feedback.configure(text="輪到你走棋。", fg=MUTED)

    def cancel_job(self):
        self.ticket += 1
        self.cancelled.set()
        self.busy = False

    def work(self, kind, func, *args, text):
        self.cancel_job()
        cancelled = self.cancelled = Event()
        results, ticket = self.results, self.ticket
        self.busy = True
        self.feedback.configure(text=text, fg=MUTED)
        self.render()

        def run():
            try:
                result = func(*args, cancelled=cancelled.is_set)
                error = None
            except SearchLimit:
                error, result = "這次搜尋尚未完成，可以再試一次。", None
            except Exception as exc:
                error, result = f"無法完成本次運算：{exc}", None
            if not cancelled.is_set():
                results.put((ticket, kind, result, error))

        Thread(target=run, daemon=True).start()

    def poll(self):
        while True:
            try:
                ticket, kind, result, error = self.results.get_nowait()
            except queue.Empty:
                return
            if ticket != self.ticket:
                continue
            self.busy = False
            if error:
                self.feedback.configure(text=error, fg="#efb47d")
            elif kind == "new":
                self.puzzle = result
                self.retry()
                continue
            elif kind == "move":
                move, (accepted, reply) = result
                self.finish_move(move, accepted, reply)
            else:
                self.hint = result
                self.feedback.configure(text="箭頭已標出一個可行的答案。" if result else "目前找不到可用的提示。", fg=MUTED)
            self.render()

    def new_puzzle(self):
        previous = self.puzzle.fen if self.puzzle else None
        self.selected = self.hint = None
        self.work("new", generate_puzzle, self.MODES[self.mode.get()], None, previous, text="正在生成並檢查題目…")

    def retry(self):
        if self.puzzle is None:
            return
        self.cancel_job()
        self.board = chess.Board(self.puzzle.fen)
        self.human = self.board.turn
        self.remaining = self.puzzle.moves
        self.solved = False
        self.selected = self.hint = None
        self.moves.clear()
        self.feedback.configure(text="輪到你走棋。", fg=MUTED)
        self.render()

    def show_hint(self):
        if self.puzzle and not (self.busy or self.solved):
            self.work("hint", puzzle_hint, self.board.copy(), self.puzzle, self.remaining, text="正在尋找可行走法…")

    def apply_pair(self, move, reply):
        for played in (move, reply):
            if played:
                self.moves.append(self.board.san(played))
                self.board.push(played)

    def finish_move(self, move, accepted, reply):
        goal = "強制將殺" if self.puzzle.kind == "mate" else "取得目標子力收益"
        if not accepted:
            self.feedback.configure(text=f"這步無法在剩餘步數內{goal}，試試其他走法。", fg="#efb47d")
            return
        self.apply_pair(move, reply)
        self.remaining -= 1
        self.solved = self.board.is_checkmate() or self.remaining == 0
        status = "這步保住了解題路線，請繼續走棋。"
        if self.solved:
            if self.puzzle.kind == "mate":
                status = "將殺成功！"
            else:
                gain = material(self.board, self.human) - self.puzzle.target + MIN_GAIN
                status = f"解題成功！淨賺 {gain/100:.2f} 分子力。"
        self.feedback.configure(text=status, fg="#b5efaa")

    def play(self, move):
        if not self.puzzle or self.busy or self.solved or move not in self.board.legal_moves:
            return
        self.selected = self.hint = None

        def verify(board, candidate, puzzle, remaining, cancelled):
            return candidate, check_move(board, candidate, puzzle, remaining, cancelled)

        self.work("move", verify, self.board.copy(), move, self.puzzle, self.remaining, text="正在驗證這步走法…")

    def render(self):
        color = "白棋" if self.human else "黑棋"
        self.side_label.configure(text=f"你執{color}" if self.puzzle else "")
        if self.puzzle is None:
            title, instructions = "殘局題目", "選擇題型，或讓程式隨機出題。"
        elif self.puzzle.kind == "mate":
            title = f"{self.puzzle.moves} 步內強制將殺"
            instructions = "對手會採用拖延將殺的防守。"
        else:
            title = f"{self.puzzle.moves} 步有利換子"
            instructions = f"走完這段攻防後淨賺至少 {MIN_GAIN/100:g} 分子力。可以先走非吃子的準備步。"
        if self.puzzle and not self.solved:
            instructions += f"你還有 {self.remaining} 步。"
        self.objective.configure(text=title)
        self.instructions.configure(text=instructions)
        self.move_label.configure(text="　".join(self.moves))
        self.hint_button.configure(state="normal" if self.puzzle and not (self.solved or self.busy) else "disabled")
        self.retry_button.configure(state="normal" if self.puzzle else "disabled")
        self.draw_board()

    def draw_board(self):
        self.cell, self.origin = draw_position(self.canvas, self.board, self.human, self.selected)
        if self.hint:
            draw_best_arrow(self.canvas, self.board, self.hint, self.human, self.cell, self.origin)

    def click_board(self, event):
        if not self.puzzle or self.busy or self.solved:
            return
        x, y = self.origin
        square = square_at((event.x-x)//self.cell, (event.y-y)//self.cell, self.human)
        if square is not None and self.selected is not None:
            moves = [move for move in self.board.legal_moves if move.from_square == self.selected and move.to_square == square]
            if moves:
                move = self.app.choose_promotion(moves) if moves[0].promotion else moves[0]
                if move:
                    self.play(move)
                return
        self.selected = square if square is not None and square != self.selected and self.board.color_at(square) == self.human else None
        self.draw_board()
