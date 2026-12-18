"""In-place tour. Preview the actual controls with an independent chess board."""
import ctypes
from dataclasses import dataclass
import sys
import tkinter as tk
from tkinter import ttk

import chess

from board_ui import MOVE_BADGES, draw_badge, draw_best_arrow, draw_position
from desk_theme import ACCENT, BG, BRASS, CONTROL, FONT, MUTED, PANEL, TEXT
from game import square_at


@dataclass(frozen=True)
class Lesson:
    chapter: str
    target: str
    title: str
    text: str
    prompt: str = ""
    fen: str = chess.STARTING_FEN
    setup: tuple = ()
    moves: tuple = ()
    success: str = ""


PLAY, DRILL, REVIEW = "棋局對弈", "殘局練習", "棋局復盤"
OPENING = ("e2e4", "e7e5")
MATE = "k7/8/1QK5/8/8/8/8/8 w - - 0 1"
TRADE = "b6r/8/4K3/7k/8/8/2Q5/4B3 w - - 0 1"
LESSONS = (
    Lesson("主選單", "welcome", "歡迎使用 Chess Desk",
           "跟著金框認識三個模式。你可以在示範棋盤上試走，也可以只看示範。原本的對局和棋譜都會保留。",
           "點亮起的「棋局對弈」或按下一步開始。"),
    Lesson(PLAY, "setup", "選棋色與難度",
           "按「＋ 新對局」選白棋或黑棋。白棋先走，選黑棋時電腦先下。Elo 越高，對手通常越強。",
           "對弈中按齒輪可以只調整難度。"),
    Lesson(PLAY, "move", "走出第一步",
           "先點棋子，再點目的格。圓點表示可走，圓環表示可吃子。",
           "點白兵 e2，再點 e4。", moves=OPENING,
           success="白兵佔住中心，電腦回應 e5。現在又輪到白棋。"),
    Lesson(PLAY, "grade", "看懂走棋評價",
           "走完後，評價會出現在棋子右上角。!! 精彩（Brilliant）、★ 最佳、✓ 很好、○ 尚可、?! 不精確、? 失誤、?? 嚴重失誤。",
           "跟著 L 形箭頭，把白馬從 g1 走到 f3。", setup=OPENING, moves=("g1f3",),
           success="✓ 很好！白馬出動了，也攻擊了 e5 的黑兵。"),
    Lesson(PLAY, "feedback", "對手剛剛有沒有失誤？",
           "棋盤下方會顯示這步的評價和損失。電腦走錯時，等你回應後才會揭曉你有沒有把握機會。",
           "按「主選單」可暫停對局，下次進入時接著下。", setup=OPENING+("g1f3",)),
    Lesson(PLAY, "history", "讀懂棋譜",
           "每列是一個回合，從左到右是回合數、白棋、黑棋。這裡的 Nf3 表示白馬走到 f3。",
           "右下角的下載圖示可以將對局存成 PGN，之後再匯入復盤。", setup=OPENING+("g1f3", "b8c6")),
    Lesson(PLAY, "tools", "對局工具",
           "從左到右是投降、悔棋、翻轉棋盤和下載棋譜。悔棋會回到你上一次下棋前。翻轉只改變觀看方向。",
           "點第三個圖示，從黑方角度看看棋盤。", setup=OPENING+("g1f3", "b8c6")),
    Lesson(DRILL, "mode", "挑選練習題",
           "可以隨機出題，或指定「五步內強制將殺」和「有利換子」。棋盤上方會標明你執哪一色。",
           "看右邊的目標與剩餘步數，只計算你走的步數。", fen=MATE),
    Lesson(DRILL, "mate", "一步將殺",
           "將殺就是讓對方的王被將軍，卻沒有任何合法走法可以解圍。",
           "把白后從 b6 移到 b7。", fen=MATE, moves=("b6b7",),
           success="將殺！白王保護了 b7 的白后，黑王無法吃后或逃走。"),
    Lesson(DRILL, "trade", "先將軍，再吃車",
           "有利換子要在兩到三步內淨賺至少 1.5 分子力。有時要先將軍，迫使對手讓開。",
           "把白后從 c2 走到 h2 將軍。", fen=TRADE, moves=("c2h2", "h5g6", "h2h8", "a8b7"),
           success="吃到黑車了！這段攻防淨賺 5 分子力。"),
    Lesson(DRILL, "retry", "卡住時怎麼辦？",
           "按「顯示提示」看建議走法，按「重試本題」恢復起始局面，按「換一題」重新出題。",
           "點亮起的「顯示提示」，看看白后的走法。", fen=TRADE),
    Lesson(REVIEW, "files", "匯入與整理棋譜",
           "上排依序是匯入 PGN、匯出主線、清空棋譜。匯入多局檔案時可選一盤。下排依序是悔棋、翻轉棋盤、回主線末端。",
           "復盤由你輪流走雙方。從主線末端下的新棋會自動儲存。", setup=OPENING),
    Lesson(REVIEW, "select", "回到之前的局面",
           "點主線棋譜上的任一步，就能回到那一步走完的局面。這盤示範棋的開局是 1. e4 e5。",
           "點棋譜裡的 e4，回到輪黑方走棋的時候。", setup=OPENING),
    Lesson(REVIEW, "branch", "試走另一條路線",
           "回到較早的局面，改走其他合法棋步就會開啟暫時分支。主線的 e5 仍會保留。",
           "把黑兵從 c7 走到 c5。", setup=("e2e4",), moves=("c7c5",),
           success="你試走了 1…c5。下一步看看怎麼回到主線。"),
    Lesson(REVIEW, "return", "保留原本的主線",
           "「結束試走」回到分岔處。「回主線末端」回到最新進度。離開復盤也會清除分支。",
           "點右下方的回主線末端圖示，找回 1…e5。", setup=("e2e4", "c7c5")),
    Lesson(REVIEW, "hint", "找出最佳走法",
           "點燈泡開關，每步分析完成就會出現淺綠箭頭。棋盤下方會顯示雙方各自的評價、分數和較佳路線。",
           "點亮燈泡，看看白馬的 L 形路線。", setup=OPENING),
    Lesson("背景音樂", "music", "播放與調整音量",
           "右上角可播放、暫停和繼續音樂。切換模式會繼續播放，播放時需要網路。",
           "可以直接試用。拖動滑桿調音量，0% 靜音。音量設定會保留。"),
    Lesson("完成", "finish", "想先試試哪個模式？",
           "點選任一模式就能開始。下次按「使用教學」可以重看，也可以從下方選單跳到指定步驟。",
           "按「完成」回主選單。"),
)


class Spotlight:
    """Four translucent child windows keep the highlighted controls exposed."""
    def __init__(self, root, px):
        self.root, self.px = root, px
        self.shades = [tk.Frame(root, bg="#030b09") for _ in range(4)]
        self.lines = [tk.Frame(root, bg="#ffd582") for _ in range(4)]
        # Child windows stay clipped to the app and follow it when minimized.
        if sys.platform == "win32":
            user = ctypes.windll.user32
            for shade in self.shades:
                hwnd = ctypes.c_void_p(shade.winfo_id())
                style = user.GetWindowLongW(hwnd, -20)
                user.SetWindowLongW(hwnd, -20, style | 0x80000)  # WS_EX_LAYERED
                if not user.SetLayeredWindowAttributes(hwnd, 0, 158, 2):
                    user.SetWindowLongW(hwnd, -20, style)
                    shade.configure(bg=BG)

    def hide(self):
        for item in self.shades + self.lines:
            item.place_forget()

    def show(self, bounds, width, height):
        left, top, right, bottom = bounds
        line = self.px(3)
        w, h = right-left, bottom-top
        boxes = [(0, 0, width, top), (0, bottom, width, height-bottom),
                 (0, top, left, h), (right, top, width-right, h),
                 (left, top, w, line), (left, bottom-line, w, line),
                 (left, top, line, h), (right-line, top, line, h)]
        for item, (x, y, dx, dy) in zip(self.shades + self.lines, boxes):
            if dx > 0 and dy > 0:
                item.place(x=x, y=y, width=dx, height=dy)
                item.lift()
            else:
                item.place_forget()


class GuidePage:
    def __init__(self, app):
        self.app, self.root, self.px = app, app.root, app.px
        px = self.px
        self.frame = tk.Frame(self.root, bg=BG)
        self.stage = tk.Frame(self.frame, bg=BG)
        self.footer = tk.Frame(self.frame, bg=PANEL)
        self.footer.pack(side="bottom", fill="x")
        self.stage.pack(fill="both", expand=True)
        track = tk.Frame(self.footer, bg=CONTROL, height=px(4))
        track.pack(fill="x")
        self.bar = tk.Frame(track, bg=ACCENT)
        nav = tk.Frame(self.footer, bg=PANEL)
        nav.pack(fill="x", padx=px(18), pady=px(10))
        self.choices = ttk.Combobox(nav, state="readonly", font=(FONT, 10), width=28,
                                    values=[f"{i}. {s.chapter} · {s.title}" for i, s in enumerate(LESSONS, 1)])
        self.choices.pack(side="left")
        self.choices.bind("<<ComboboxSelected>>", lambda _: self.show(self.choices.current()))
        self.next_button = app.button(nav, "下一步  ›", self.advance, primary=True)
        self.next_button.pack(side="right")
        self.progress = app.label(nav, "", bg=PANEL, fg=ACCENT, font=("Segoe UI", 11, "bold"))
        self.progress.pack(side="right", padx=px(15))
        self.previous = app.button(nav, "‹  上一步", self.back)
        self.previous.pack(side="right")
        self.skip = app.button(nav, "跳過", app.show_menu)
        self.skip.pack(side="right", padx=px(8))

        self.spot = Spotlight(self.root, px)
        self.card = tk.Frame(self.root, bg=PANEL, padx=px(18), pady=px(16),
                             highlightbackground=BRASS, highlightthickness=px(1))
        self.badge = app.label(self.card, "", bg=CONTROL, fg=ACCENT,
                               font=(FONT, 10, "bold"), padx=px(8), pady=px(3))
        self.badge.pack(anchor="w")
        self.title = app.label(self.card, "", bg=PANEL, font=(FONT, 16, "bold"))
        self.title.pack(anchor="w", pady=(px(7), px(5)))
        self.explanation = app.label(self.card, "", bg=PANEL, fg=TEXT, justify="left", anchor="w")
        self.explanation.pack(fill="x")
        self.prompt = app.label(self.card, "", bg=PANEL, fg=ACCENT, justify="left", anchor="w",
                                font=(FONT, 11, "bold"))
        self.prompt.pack(fill="x", pady=(px(9), 0))
        self.actions = tk.Frame(self.card, bg=PANEL)
        self.demo = app.button(self.actions, "▶  看示範", self.animate, primary=True)
        self.demo.pack(side="left")
        self.reset = app.button(self.actions, "重新練習", self.restart)
        self.reset.pack(side="right")
        self.page = self.canvas = self.timer = self.layout_job = None
        self.active = False
        self.original_tags = {}
        self.tag = "ChessDeskGuide"
        for event in ("<ButtonPress>", "<ButtonRelease>", "<MouseWheel>", "<KeyPress>", "<KeyRelease>",
                      "<Enter>", "<Leave>", "<FocusIn>", "<FocusOut>"):
            self.root.bind_class(self.tag, event, self.intercept)
        self.root.bind_class(self.tag, "<Configure>", self.configure)
        self.stage.bind("<Configure>", self.schedule)
        self.card.bind("<Configure>", self.resize_card)
        self.card_center = None
        for key, action in (("Left", self.back), ("Right", self.advance), ("Return", self.advance)):
            self.root.bind(f"<{key}>", lambda event, fn=action: self.keyboard(event, fn), add="+")

    def keyboard(self, event, action):
        if self.active and event.widget not in (self.choices, self.app.header.volume):
            if event.keysym == "Return" and isinstance(event.widget, tk.Button):
                event.widget.invoke()
                return "break"
            action()
            return "break"

    def enter(self):
        a, e = self.app, self.app.endgame
        self.active = True
        self.feedback = e.feedback.cget("text"), e.feedback.cget("fg")
        self.mode = e.mode.get()
        self.status = a.status.get(), a.detail.get()
        self.show(0)

    def release_page(self):
        if self.page:
            self.page.place_forget()
        for widget, tags in self.original_tags.items():
            widget.bindtags(tags)
        self.original_tags.clear()
        self.page = None

    def leave(self):
        self.active = False
        self.card_center = None
        self.stop()
        if self.layout_job:
            self.root.after_cancel(self.layout_job)
            self.layout_job = None
        self.card.place_forget()
        self.spot.hide()
        self.release_page()
        a, e = self.app, self.app.endgame
        e.mode.set(self.mode)
        e.feedback.configure(text=self.feedback[0], fg=self.feedback[1])
        e.render()
        a.replay.refresh()
        a.render()
        a.status.set(self.status[0])
        a.detail.set(self.status[1])

    def guard(self, widget):
        # A private bindtag handles preview input before any real action or shortcut.
        self.original_tags[widget] = widget.bindtags()
        widget.bindtags((self.tag, *widget.bindtags()))
        for child in widget.winfo_children():
            self.guard(child)

    def configure(self, event):
        if event.widget is self.canvas:
            self.draw()
            self.schedule()
            return "break"
        if event.widget in self.targets:
            self.schedule()

    def intercept(self, event):
        if event.type == tk.EventType.KeyPress:
            if event.keysym == "Escape":
                self.app.show_menu()
            else:
                self.next_button.focus_set()
        elif event.type == tk.EventType.ButtonRelease and event.num == 1:
            # Keep the preview guard through release, even when the click changes page.
            self.activate(event)
        return "break"

    def show(self, index):
        self.stop()
        self.index = index
        step = self.lesson = LESSONS[index]
        self.board = chess.Board(step.fen)
        for move in step.setup:
            self.board.push_uci(move)
        self.white_bottom = True
        self.selected = None
        self.ply = 0
        self.arrow = chess.Move.from_uci(step.moves[0]) if step.moves else None
        a = self.app
        page, canvas = {PLAY: (a.play_page, a.canvas), DRILL: (a.endgame.frame, a.endgame.canvas),
                        REVIEW: (a.replay.frame, a.replay.canvas)}.get(step.chapter, (a.menu_page, None))
        self.canvas = canvas
        if self.page is not page:
            self.release_page()
            self.page = page
            self.guard(page)
            self.page.place(in_=self.stage, relwidth=1, relheight=1)
            self.root.tk.call("raise", page._w)
        self.choices.current(index)
        self.progress.configure(text=f"{index+1} / {len(LESSONS)}")
        self.bar.place(relwidth=(index+1)/len(LESSONS), relheight=1)
        self.previous.configure(state="normal" if index else "disabled")
        last = index == len(LESSONS)-1
        self.next_button.configure(text="完成" if last else "下一步  ›")
        self.next_button.focus_set()
        self.badge.configure(text=f"{step.chapter}    ·    {index+1:02d}")
        self.title.configure(text=step.title)
        self.explanation.configure(text=step.text)
        self.prompt.configure(text=step.prompt, fg=ACCENT)
        if step.moves:
            self.actions.pack(fill="x", pady=(self.px(14), 0))
        else:
            self.actions.pack_forget()
        self.preview()
        self.focus(*self.target_widgets())

    def target_widgets(self):
        a, e, r = self.app, self.app.endgame, self.app.replay
        return {
            "welcome": (a.mode_buttons[0],), "setup": (a.start_btn, a.settings_btn),
            "feedback": (a.board_feedback, a.board_chance), "history": (a.history,),
            "tools": (a.flip_btn.master,), "mode": (e.choices, e.objective, e.instructions),
            "retry": (e.hint_button.master,), "files": (r.hint_button.master,),
            "select": (r.main_tree,), "return": (r.latest_button,), "hint": (r.hint_button,),
            "music": (a.header.button, a.header.volume), "finish": tuple(a.mode_buttons)
        }.get(self.lesson.target, (self.canvas,))

    def focus(self, *widgets):
        self.targets = widgets
        self.schedule()

    def schedule(self, _event=None):
        if self.active and not self.layout_job:
            self.layout_job = self.root.after_idle(self.layout)

    def layout(self):
        self.layout_job = None
        px, root = self.px, self.root
        width = root.winfo_width()
        height = self.footer.winfo_rooty()-root.winfo_rooty()
        if not self.active or height < px(300) or width < px(600):
            return
        boxes = []
        for widget in self.targets:
            x = widget.winfo_rootx()-root.winfo_rootx()
            y = widget.winfo_rooty()-root.winfo_rooty()
            boxes.append((x, y, x+widget.winfo_width(), y+widget.winfo_height()))
        pad = px(6)
        left = max(0, min(b[0] for b in boxes)-pad)
        top = max(0, min(b[1] for b in boxes)-pad)
        right = min(width, max(b[2] for b in boxes)+pad)
        bottom = min(height, max(b[3] for b in boxes)+pad)
        if right <= left or bottom <= top:
            return
        self.bounds = (left, top, right, bottom)
        self.spot.show(self.bounds, width, height)
        gap = px(16)
        # Put the caption in the larger free column, or above the final three cards.
        space = max(left, width-right)
        if space >= px(292):
            w = min(space-2*gap, px(370))
            x = right+gap if width-right >= left else left-w-gap
            cy = (top+bottom)//2
        else:
            w = min(width-2*gap, px(590))
            x = (width-w)//2
            cy = top//2 if top > height-bottom else (height+bottom)//2
        for label in (self.title, self.explanation, self.prompt):
            label.configure(wraplength=w-px(42))
        self.card_center = cy, height
        self.card.place(x=x, width=w, anchor="w")
        self.card.lift()
        self.resize_card()

    def resize_card(self, _event=None):
        if not self.card_center:
            return
        cy, height = self.card_center
        margin = self.px(9)
        half = (self.card.winfo_reqheight()+1)//2
        y = max(margin+half, min(height-margin-half, cy))
        if self.card.place_info().get("y") != str(y):
            self.card.place_configure(y=y)

    def preview(self):
        a, e, r = self.app, self.app.endgame, self.app.replay
        step, key = self.lesson, self.lesson.target
        if step.chapter == PLAY:
            a.opponent.configure(text="電腦 · 約 1100 Elo · 黑棋")
            a.player.configure(text="你  ·  白棋")
            a.status.set("教學示範")
            a.detail.set("示範局面不會更動你的對局。")
            a.board_feedback.configure(text="✓  很好 · 你走了 Nf3" if key == "feedback" else "走完後，看看棋子右上角的符號。", fg=TEXT)
            a.board_chance.configure(text="白馬控制中心，也威脅到 e5 的黑兵。" if key == "feedback" else "")
            a.undo_btn.configure(state="normal" if step.setup else "disabled")
            a.resign_btn.configure(state="normal")
            a.history.delete(*a.history.get_children())
            moves = []
            board = chess.Board()
            for move in self.board.move_stack:
                moves.append(board.san(move))
                board.push(move)
            for i in range(0, len(moves), 2):
                a.history.insert("", "end", values=(i//2+1, *moves[i:i+2]))
        elif step.chapter == DRILL:
            trade = step.fen == TRADE
            e.mode.set("有利換子" if trade else "五步內強制將殺")
            e.side_label.configure(text="你執白棋")
            e.objective.configure(text="2 步有利換子" if trade else "1 步內強制將殺")
            remaining = (2 if trade else 1) - (self.ply+1)//2
            e.instructions.configure(text=(f"你還有 {remaining} 步。" if remaining else "已完成本題。"))
            e.feedback.configure(text="輪到白棋走棋。", fg=MUTED)
            e.move_label.configure(text="")
            e.retry_button.configure(state="normal")
            e.hint_button.configure(state="normal")
        elif step.chapter == REVIEW:
            branching = key == "return" or (key == "branch" and self.ply)
            index = 1 if branching or key == "branch" else 2
            r._fill_tree(r.main_tree, chess.Board(), [chess.Move.from_uci(m) for m in OPENING], index, start=True)
            if branching:
                r.branch_panel.pack(side="bottom", fill="x", before=r.main_tree.master)
                first = chess.Board()
                first.push_uci("e2e4")
                r._fill_tree(r.branch_tree, first, [chess.Move.from_uci("c7c5")], 1)
            else:
                r.branch_panel.pack_forget()
            r.turn_label.configure(text="輪到白棋" if self.board.turn else "輪到黑棋")
            r.progress.configure(text="教學示範 · 1. e4 e5")
            r.grade_label.configure(text="主線與分支" if branching else "示範棋譜", fg=ACCENT)
            r.score_label.configure(text="回到主線即可結束試走。" if branching else "點選棋譜回看局面。")
            r.line_label.configure(text="白黑雙方都由你走棋。")
            r.undo_button.configure(state="normal")
            r.latest_button.configure(state="normal" if index == 1 else "disabled")
        self.draw()

    def draw(self):
        if not self.canvas:
            return
        self.cell, self.origin = draw_position(self.canvas, self.board, self.white_bottom, self.selected)
        if self.arrow:
            draw_best_arrow(self.canvas, self.board, self.arrow, self.white_bottom, self.cell, self.origin)
        if self.lesson.target == "feedback" or (self.lesson.target == "grade" and self.ply):
            draw_badge(self.canvas, chess.F3, self.white_bottom, self.cell, self.origin,
                       self.board.ply(), MOVE_BADGES["很好"])

    def activate(self, event):
        a, r, e = self.app, self.app.replay, self.app.endgame
        key, widget = self.lesson.target, event.widget
        if widget is self.canvas and self.lesson.moves:
            if self.arrow and not self.timer:
                x, y = self.origin
                self.click(square_at((event.x-x)//self.cell, (event.y-y)//self.cell, self.white_bottom))
        elif key == "finish" and widget in a.mode_buttons:
            widget.invoke()
        elif key == "welcome" and widget is a.mode_buttons[0]:
            self.advance()
        elif key == "setup" and widget in (a.start_btn, a.settings_btn):
            self.advance()
        elif key == "tools" and widget is a.flip_btn:
            self.white_bottom = not self.white_bottom
            self.draw()
            self.focus(self.canvas)
            self.message("現在從黑方看棋盤，白棋仍然先走。點棋盤可回到工具列。" if not self.white_bottom
                         else "已經轉回白方視角。點棋盤可回到工具列。")
        elif key == "select" and widget is r.main_tree:
            if r.main_tree.identify_row(event.y) == "1":
                self.advance()
            else:
                self.message("請點白方 e4 那一列。", False)
        elif key == "return" and widget is r.latest_button:
            self.board.pop()
            self.board.push_uci("e7e5")
            r.branch_panel.pack_forget()
            r.main_tree.selection_set("2")
            r.latest_button.configure(state="disabled")
            r.grade_label.configure(text="已回到主線")
            r.score_label.configure(text="1. e4 e5")
            self.draw()
            self.focus(r.main_tree)
            self.message("主線還是 1. e4 e5，試走的 c5 已經清除。")
        elif (key == "hint" and widget is r.hint_button) or (key == "retry" and widget is e.hint_button):
            self.arrow = chess.Move.from_uci("g1f3" if key == "hint" else "c2h2")
            self.draw()
            self.focus(self.canvas)
            self.message("這是示範箭頭。點棋盤可隱藏，再按一次提示就能重看。")
        elif key in ("hint", "retry", "tools") and widget is self.canvas:
            self.arrow = None
            self.draw()
            self.focus(*self.target_widgets())
            self.message(self.lesson.prompt, False)

    def message(self, text, success=True):
        self.prompt.configure(text=text, fg="#b5efaa" if success else ACCENT)
        self.schedule()

    def click(self, square):
        if square == self.arrow.from_square:
            self.selected = square if self.selected is None else None
        elif self.selected is not None and square == self.arrow.to_square:
            self.selected = None
            self.board.push_uci(self.arrow.uci())
            self.ply += 1
            if self.ply < len(self.lesson.moves):
                self.board.push_uci(self.lesson.moves[self.ply])
                self.ply += 1
            if self.ply == len(self.lesson.moves):
                self.arrow = None
                self.message(self.lesson.success)
            else:
                self.arrow = chess.Move.from_uci(self.lesson.moves[self.ply])
                self.message("黑王走到 g6。第二步，從 h2 沿直線吃掉 h8 的黑車。", False)
            self.preview()
            if self.lesson.chapter == DRILL:
                self.app.endgame.feedback.configure(text="解題成功！" if not self.arrow else "你還有 1 步。")
        else:
            self.selected = None
            self.message(f"再試一次。先點 {chess.square_name(self.arrow.from_square)}，"
                         f"再點 {chess.square_name(self.arrow.to_square)}。", False)
        self.draw()

    def stop(self):
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.demo.configure(text="▶  看示範")

    def restart(self):
        self.show(self.index)

    def animate(self):
        if self.timer:
            self.stop()
            return
        if not self.arrow:
            self.restart()
        self.demo.configure(text="Ⅱ  暫停")
        self.tick()

    def tick(self):
        self.timer = None
        self.click(self.arrow.to_square if self.selected is not None else self.arrow.from_square)
        if self.arrow:
            self.timer = self.root.after(850, self.tick)
        else:
            self.stop()

    def back(self):
        if self.index:
            self.show(self.index-1)

    def advance(self):
        if self.index == len(LESSONS)-1:
            self.app.show_menu()
        else:
            self.show(self.index+1)
