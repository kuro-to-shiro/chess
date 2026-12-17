"""Native desktop layout: board workspace and a notation-only sidebar."""
import tkinter as tk
from tkinter import ttk, messagebox
from training import DIFFICULTIES

BG = "#131c27"
PANEL = "#1c2836"
TEXT = "#ecf0ef"
MUTED = "#a6b4c2"
ACCENT = "#d6b778"
FONT = "Microsoft JhengHei UI"


class HoverTip:
    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self.timer = None
        self.window = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<FocusIn>", self.schedule, add="+")
        for event in ("<Leave>", "<FocusOut>", "<ButtonPress>", "<Destroy>"):
            widget.bind(event, self.hide, add="+")

    def schedule(self, _event=None):
        self.hide()
        self.timer = self.widget.after(450, self.show)

    def show(self):
        self.timer = None
        if not self.widget.winfo_exists():
            return
        self.window = tk.Toplevel(self.widget)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        tk.Label(self.window, text=self.text, bg="#344658", fg=TEXT,
                 font=(FONT, 10), padx=10, pady=6).pack()
        self.window.update_idletasks()
        x = min(self.widget.winfo_rootx(), self.widget.winfo_screenwidth()-self.window.winfo_reqwidth()-8)
        y = max(0, self.widget.winfo_rooty()-self.window.winfo_reqheight()-7)
        self.window.geometry(f"+{max(0, x)}+{y}")

    def hide(self, _event=None):
        if self.timer:
            self.widget.after_cancel(self.timer)
            self.timer = None
        if self.window:
            self.window.destroy()
            self.window = None


class IconButton(tk.Button):
    def __init__(self, master, icon_images, **options):
        self.icon_images = icon_images
        super().__init__(master, **options)

    def configure(self, cnf=None, **kwargs):
        state = kwargs.get("state") or (cnf.get("state") if isinstance(cnf, dict) else None)
        if state and self.icon_images:
            kwargs["image"] = self.icon_images[1 if state == "disabled" else 0]
        return super().configure(cnf, **kwargs)

    config = configure


def icon_button(app, parent, name, fallback, label, command, asset_root):
    px = app.px
    options = dict(text="", command=command, bg="#293b4b", fg=TEXT,
                   activebackground="#3a5265", activeforeground=TEXT,
                   disabledforeground="#657582", relief="flat", bd=0,
                   cursor="hand2", takefocus=True)
    images = []
    try:
        divisor = max(1, round(128/px(26)))
        for suffix in ("", "-disabled"):
            original = tk.PhotoImage(file=str(asset_root / "icons" / f"{name}{suffix}.png"))
            images.append(original.subsample(divisor))
        options.update(image=images[0], width=px(54), height=px(42))
    except (tk.TclError, OSError):
        options.update(text=fallback, font=("Segoe UI Symbol", 22), width=3, pady=px(4))
    button = IconButton(parent, icon_images=images, **options)
    button.tooltip = HoverTip(button, label)
    return button


def build_layout(app, asset_root):
    px = app.px
    style = ttk.Style(app.root)
    style.theme_use("clam")
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    rowheight=px(38), borderwidth=0, font=("Segoe UI", 12))
    style.configure("Treeview.Heading", background="#243545", foreground=MUTED,
                    font=(FONT, 10), padding=px(8), relief="flat")
    style.map("Treeview", background=[("selected", "#3b5365")])
    style.configure("TCombobox", fieldbackground="#2b3a4b", background="#2b3a4b",
                    foreground=TEXT, arrowcolor=ACCENT, padding=px(7))
    style.map("TCombobox", fieldbackground=[("readonly", "#2b3a4b")], foreground=[("readonly", TEXT)])

    body = tk.Frame(app.play_page, bg=BG)
    body.pack(fill="both", expand=True, padx=px(22), pady=px(16))
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(0, weight=65, minsize=px(500))
    body.grid_columnconfigure(1, weight=35, minsize=px(290))
    left = tk.Frame(body, bg=BG)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, px(22)))
    app.notation_panel = tk.Frame(body, bg=PANEL, padx=px(16), pady=px(16))
    app.notation_panel.grid(row=0, column=1, sticky="nsew")

    top = tk.Frame(left, bg=BG)
    top.pack(fill="x", padx=px(24), pady=(0, px(5)))
    navigation = tk.Frame(top, bg=BG)
    navigation.grid(row=0, column=0, padx=(0, px(10)))
    app.button(navigation, "‹ 主選單", app.show_menu).pack()
    top.grid_columnconfigure(1, weight=1)
    app.opponent = app.label(top, "電腦 · 入門（約 1100 Elo）", font=(FONT, 12, "bold"))
    app.opponent.configure(justify="left", anchor="w")
    app.opponent.grid(row=0, column=1, sticky="ew")
    top.bind("<Configure>", lambda e: app.opponent.configure(wraplength=max(px(100), e.width-px(290))))
    app.settings_btn = app.button(top, "⚙", app.open_setup)
    app.settings_btn.configure(font=("Segoe UI Symbol", 17), padx=px(10), pady=px(4))
    app.settings_btn.grid(row=0, column=3)
    app.settings_btn.tooltip = HoverTip(app.settings_btn, "對局設定：棋色與 Elo")
    app.start_btn = app.button(top, "＋ 新對局", app.open_setup)
    app.start_btn.grid(row=0, column=2, padx=(px(6), px(6)))

    # Reserve player and feedback rows before giving remaining height to the board.
    below = tk.Frame(left, bg=BG)
    below.pack(side="bottom", fill="x", padx=px(24), pady=(px(4), 0))
    player_row = tk.Frame(below, bg=BG)
    player_row.pack(fill="x", pady=(0, px(5)))
    app.player = app.label(player_row, "你 · 白棋", fg=ACCENT, font=(FONT, 11, "bold"))
    app.player.pack(side="left")
    app.label(player_row, textvariable=app.status, fg=MUTED, font=(FONT, 10)).pack(side="right")
    app.board_feedback = app.label(below, "走棋後，評價會直接標在棋子右上方。",
                                    font=(FONT, 12, "bold"), anchor="w", justify="left", wraplength=620)
    app.board_feedback.pack(fill="x", pady=(0, px(3)))
    app.board_chance = app.label(below, "", fg=MUTED, font=(FONT, 9), anchor="w", justify="left", wraplength=620)
    app.board_chance.pack(fill="x", pady=(0, px(4)))
    app.label(below, textvariable=app.detail, fg=MUTED, font=(FONT, 9), anchor="w").pack(fill="x")
    app.canvas = tk.Canvas(left, bg=BG, highlightthickness=0, bd=0)
    app.canvas.pack(fill="both", expand=True)
    app.canvas.bind("<Configure>", lambda _: app.draw_board())
    app.canvas.bind("<Button-1>", app.click_board)

    side = app.notation_panel
    heading = tk.Frame(side, bg=PANEL)
    heading.pack(fill="x", pady=(0, px(18)))
    app.label(heading, "對局棋譜", bg=PANEL, font=(FONT, 16, "bold")).pack(side="left")
    app.label(heading, "CHESS DESK", bg=PANEL, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(side="right")
    controls = tk.Frame(side, bg=PANEL)
    controls.pack(side="bottom", fill="x", pady=(px(16), 0))
    tk.Frame(controls, bg="#304151", height=1).pack(fill="x", pady=(0, px(14)))
    row = tk.Frame(controls, bg=PANEL)
    row.pack(fill="x")
    for index in range(4):
        row.grid_columnconfigure(index, weight=1, uniform="actions")
    actions = [("resign_btn", "flag", "⚑", "投降", app.resign),
               ("undo_btn", "undo", "↶", "悔棋 · Ctrl+Z", app.undo),
               ("flip_btn", "flip", "⇄", "翻轉棋盤 · Ctrl+F", app.flip),
               ("export_btn", "download", "↓", "下載棋譜 PGN · Ctrl+S", app.export)]
    for index, (attr, icon, fallback, label, command) in enumerate(actions):
        button = icon_button(app, row, icon, fallback, label, command, asset_root)
        button.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else px(4), 0))
        setattr(app, attr, button)

    history_frame = tk.Frame(side, bg=PANEL)
    history_frame.pack(fill="both", expand=True)
    app.history = ttk.Treeview(history_frame, columns=("n", "w", "b"), show="headings", selectmode="browse", height=12)
    for col, title, width in [("n", "回合", 48), ("w", "白棋", 112), ("b", "黑棋", 112)]:
        app.history.heading(col, text=title)
        app.history.column(col, width=px(width), minwidth=px(35), anchor="center", stretch=col != "n")
    app.history.tag_configure("even", background="#20303f")
    app.history.tag_configure("latest", background="#304556", foreground=TEXT)
    scroll = ttk.Scrollbar(history_frame, orient="vertical", command=app.history.yview)
    app.history.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    app.history.pack(fill="both", expand=True)
    for key, action in (("n", app.open_setup), ("z", app.undo), ("f", app.flip), ("s", app.export)):
        app.root.bind(f"<Control-{key}>", lambda _, callback=action: app.play_shortcut(callback))


def build_navigation(app):
    px = app.px
    app.menu_page = tk.Frame(app.root, bg=BG)
    content = tk.Frame(app.menu_page, bg=BG)
    content.place(relx=.5, rely=.47, relwidth=.87, anchor="center")
    app.label(content, "CHESS DESK", fg=ACCENT, font=("Segoe UI", 13, "bold")).pack(anchor="w")
    app.label(content, "主選單", font=(FONT, 35, "bold")).pack(anchor="w", pady=(px(4), px(30)))

    cards = tk.Frame(content, bg=BG)
    cards.pack(fill="x")
    modes = (
        ("棋局對弈", "♞", "選擇棋色與難度，和電腦對弈。", "進入對弈  →", app.show_play),
        ("殘局練習", "♔", "從特定殘局開始，練習關鍵走法。", "尚未開放  →", None),
        ("棋局復盤", "♜", "匯入棋譜或自行擺譜，試走其他路線。", "進入復盤  →", app.show_replay),
    )
    app.mode_buttons = []
    for column, (title, symbol, description, button_text, action) in enumerate(modes):
        cards.grid_columnconfigure(column, weight=1, uniform="mode")
        card = tk.Frame(cards, bg=PANEL, highlightbackground="#56616c" if action else "#304151",
                        highlightthickness=1)
        card.grid(row=0, column=column, sticky="nsew", padx=(px(14) if column else 0, 0))
        accent = tk.Frame(card, bg=ACCENT if action else "#405667", height=px(3))
        accent.pack(fill="x")
        inner = tk.Frame(card, bg=PANEL, padx=px(20), pady=px(18))
        inner.pack(fill="both", expand=True)
        app.label(inner, symbol, bg=PANEL, fg=ACCENT if action else MUTED,
                  font=("Segoe UI Symbol", 31)).pack(anchor="w")
        app.label(inner, title, bg=PANEL, font=(FONT, 19, "bold")).pack(anchor="w", pady=(px(6), px(6)))
        copy = app.label(inner, description, bg=PANEL, fg=MUTED, justify="left", anchor="w", wraplength=px(180))
        copy.pack(fill="x", pady=(0, px(18)))
        inner.bind("<Configure>", lambda e, label=copy: label.configure(wraplength=max(px(120), e.width-px(40))))
        command = action or (lambda name=title, glyph=symbol: app.show_placeholder(name, glyph))
        button = app.button(inner, button_text, command, primary=bool(action))
        button.pack(side="bottom", fill="x")
        app.mode_buttons.append(button)
    app.play_menu_btn = app.mode_buttons[0]

    app.placeholder_page = tk.Frame(app.root, bg=BG)
    feature = tk.Frame(app.placeholder_page, bg=PANEL, highlightbackground="#304151", highlightthickness=1,
                       padx=px(48), pady=px(32))
    feature.place(relx=.5, rely=.47, anchor="center")
    app.placeholder_icon = app.label(feature, "", bg=PANEL, fg=ACCENT, font=("Segoe UI Symbol", 40))
    app.placeholder_icon.pack()
    app.placeholder_title = app.label(feature, "", bg=PANEL, font=(FONT, 25, "bold"))
    app.placeholder_title.pack(pady=(px(6), px(8)))
    app.label(feature, "此功能尚未開放。", bg=PANEL, fg=MUTED, font=(FONT, 12)).pack()
    app.placeholder_back_btn = app.button(feature, "‹ 返回主選單", app.show_menu)
    app.placeholder_back_btn.pack(pady=(px(24), 0))


def show_setup(app):
    if app.setup_dialog and app.setup_dialog.winfo_exists():
        app.setup_dialog.lift()
        return
    px = app.px
    dialog = tk.Toplevel(app.root)
    app.setup_dialog = dialog
    dialog.title("對局設定")
    dialog.configure(bg=PANEL, padx=px(24), pady=px(22))
    dialog.transient(app.root)
    dialog.resizable(False, False)
    side = tk.StringVar(dialog, value=app.side.get())
    difficulty = tk.StringVar(dialog, value=app.difficulty.get())
    app.label(dialog, "開始你的下一盤棋", bg=PANEL, font=(FONT, 17, "bold")).pack(anchor="w")
    app.label(dialog, "選擇棋色", bg=PANEL, fg=MUTED).pack(anchor="w", pady=(px(20), px(8)))
    colors = tk.Frame(dialog, bg=PANEL)
    colors.pack(fill="x")
    for value, title in [("white", "白棋 · 先手"), ("black", "黑棋 · 後手")]:
        tk.Radiobutton(colors, text=title, variable=side, value=value, indicatoron=False,
                       font=(FONT, 12), bg="#2b3a4b", fg=TEXT, selectcolor="#526f68",
                       activebackground="#425766", activeforeground=TEXT, bd=0,
                       padx=px(20), pady=px(12)).pack(side="left", expand=True, fill="x", padx=(0, px(4)))
    app.label(dialog, "對手難度", bg=PANEL, fg=MUTED).pack(anchor="w", pady=(px(18), px(8)))
    combo = ttk.Combobox(dialog, textvariable=difficulty, values=[d.label for d in DIFFICULTIES],
                         state="readonly", font=(FONT, 12), width=28)
    combo.pack(fill="x")
    app.label(dialog, "Elo 為訓練估計值，電腦會自行安排搜尋。", bg=PANEL, fg=MUTED,
              font=(FONT, 9)).pack(anchor="w", pady=(px(8), px(18)))
    def close():
        app.claim_btn = None
        app.setup_dialog = None
        dialog.destroy()
    def start():
        if app.started and app.game.board.move_stack and app.game.result == "*":
            if not messagebox.askyesno("開始新對局", "目前的對局將結束。要開始新的一盤嗎？", parent=dialog):
                return
        app.side.set(side.get())
        app.difficulty.set(difficulty.get())
        close()
        app.new_game(confirm=False)
    app.button(dialog, "開始新對局", start, primary=True).pack(fill="x")
    if app.started and app.game.result == "*":
        def apply_difficulty():
            app.difficulty.set(difficulty.get())
            app.change_difficulty()
            app.render()
            close()
        app.button(dialog, "僅套用難度到目前對局", apply_difficulty).pack(fill="x", pady=(px(8), 0))
        if app.game.human_turn and app.game.board.can_claim_draw():
            def claim():
                close()
                app.claim()
            app.claim_btn = app.button(dialog, "½ 宣告和棋", claim)
            app.claim_btn.pack(fill="x", pady=(px(8), 0))
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", lambda _: close())
    dialog.update_idletasks()
    x = app.root.winfo_rootx()+(app.root.winfo_width()-dialog.winfo_reqwidth())//2
    y = app.root.winfo_rooty()+(app.root.winfo_height()-dialog.winfo_reqheight())//2
    dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
    dialog.grab_set()
    combo.focus_set()
