"""Scalable desk artwork, shared navigation and interactive mode cards."""
import tkinter as tk

from PIL import Image, ImageTk

BG = "#241a14"
PANEL = "#0d3529"
TEXT = "#fff1d7"
MUTED = "#d1c7ad"
ACCENT = "#e0bc79"
BRASS = "#977342"
CONTROL = "#214d3e"
HOVER = "#316650"
FONT = "Microsoft JhengHei UI"


class DeskArt:
    """Use the supplied design as a sprite sheet, with live text and controls."""

    def __init__(self, path):
        with Image.open(path) as source:
            self.sheet = source.convert("RGB")

    def sprite(self, box, width, height):
        return self.sheet.resize((width, height), Image.Resampling.LANCZOS, box=box)

    def wood(self, width, height):
        strip_height = max(1, round(width * .205))
        strip = self.sprite((298, 75, 1344, 288), width, strip_height)
        reverse = strip.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        surface = Image.new("RGB", (width, height))
        for y in range(0, height, 2 * strip_height):
            surface.paste(strip, (0, y))
            surface.paste(reverse, (0, y + strip_height))
        return surface

    def card(self, column, width, height):
        x = (79, 482, 886)[column]
        card = Image.new("RGB", (width, height))
        piece_bottom = round(height * .528)
        foot = round(height * .937)
        # Preserve the sculpted piece, brass trim and corner studs separately
        # from the live title, description and button.
        card.paste(self.sprite((x, 292, x+379, 498), width, piece_bottom))
        card.paste(self.sprite((x, 487, x+379, 501), width, foot-piece_bottom), (0, piece_bottom))
        card.paste(self.sprite((x, 656, x+379, 681), width, height-foot), (0, foot))
        button_width, button_height = round(width*.848), round(height*.137)
        button = Image.new("RGB", (button_width, button_height))
        half = button_width // 2
        # Scale the metal inlay between the rounded ends to fit each caption.
        edge = round(width*.05)
        for left, right, start, end in ((108, 127, 0, edge), (127, 210, edge, half),
                                        (327, 410, half, button_width-edge), (410, 430, button_width-edge, button_width)):
            button.paste(self.sprite((left, 599, right, 652), end-start, button_height), (start, 0))
        card.paste(button, ((width-button_width)//2, round(height*.79)))
        return card


class DeskHeader(tk.Frame):
    MUSIC = {
        "stopped": "♫   播放音樂   ▶",
        "loading": "♫   連線中…   Ⅱ",
        "playing": "♫   暫停音樂   Ⅱ",
        "paused": "♫   繼續播放   ▶",
        "failed": "♫   連線失敗，重試",
        "blocked": "♫   播放受阻，重試",
        "unavailable": "♫   播放器無法啟動",
    }

    def __init__(self, app):
        px = app.px
        super().__init__(app.root, bg=BG, height=px(66))
        self.pack(side="top", fill="x")
        self.pack_propagate(False)
        tk.Frame(self, bg=BRASS, height=px(2)).pack(side="bottom", fill="x")
        self.logo = ImageTk.PhotoImage(app.art.sprite((76, 10, 118, 62), px(38), px(47)), master=self)
        self.bind("<Destroy>", self.release)
        tk.Label(self, image=self.logo, bg=BG, bd=0).pack(side="left", padx=(px(32), px(7)))
        brand = tk.Frame(self, bg=BG)
        brand.pack(side="left")
        tk.Label(brand, text="CHESS DESK", bg=BG, fg=ACCENT, font=("Georgia", 15, "bold"),
                 padx=0, pady=0).pack(anchor="w")
        self.section = tk.Label(brand, bg=BG, fg=MUTED, font=("Segoe UI", 8), padx=0, pady=0)
        self.section.pack(anchor="w")
        self.music = app.music
        self.current = None
        self.level = tk.IntVar(self, value=self.music.volume)
        self.volume_text = tk.StringVar(self, value=f"{self.music.volume}%")
        tk.Label(self, textvariable=self.volume_text, font=("Segoe UI", 10, "bold"),
                 bg=BG, fg=ACCENT, width=5, anchor="e").pack(side="right", padx=(0, px(32)))
        self.volume = tk.Scale(self, variable=self.level, from_=0, to=100, orient="horizontal",
                               length=px(130), width=px(9), showvalue=False,
                               bg=ACCENT, troughcolor="#58452f", activebackground=TEXT,
                               fg=ACCENT, sliderlength=px(14), highlightthickness=1, highlightbackground=BG,
                               highlightcolor=BRASS, bd=0, relief="flat", sliderrelief="flat", takefocus=True,
                               cursor="hand2")
        self.level.trace_add("write", self.change_volume)
        self.volume.bind("<ButtonRelease-1>", lambda _: self.music.save_volume())
        self.volume.bind("<KeyRelease>", lambda _: self.music.save_volume())
        self.volume.pack(side="right", padx=(px(7), px(4)))
        tk.Label(self, text="音量", font=(FONT, 10), bg=BG, fg=MUTED).pack(side="right")
        tk.Frame(self, bg=BRASS, width=1, height=px(21)).pack(side="right", padx=px(16))
        self.button = tk.Button(self, command=self.toggle, bg=BG, fg=ACCENT, activebackground="#493324",
                                activeforeground=TEXT, font=(FONT, 11, "bold"), cursor="hand2",
                                relief="flat", bd=0, padx=px(15), pady=px(7), takefocus=True)
        self.button.pack(side="right")
        self.sync()

    def change_volume(self, *_):
        self.music.set_volume(self.level.get())
        self.volume_text.set(f"{self.music.volume}%")

    def release(self, _event):
        self.logo = None

    def sync(self):
        self.music.poll()
        if self.music.state != self.current:
            self.current = self.music.state
            self.button.configure(text=self.MUSIC[self.current])

    def toggle(self):
        self.music.toggle()
        self.sync()


class WoodSurface(tk.Canvas):
    def __init__(self, parent, art):
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0)
        self.art = art
        self.wood_image = None
        self.wood_item = self.create_image(0, 0, anchor="nw")
        self.bind("<Configure>", self.resize)
        self.bind("<Destroy>", self.release_wood)

    def release_wood(self, _event):
        self.wood_image = None

    def resize(self, event):
        if event.width < 2 or event.height < 2:
            return
        self.wood_image = ImageTk.PhotoImage(self.art.wood(event.width, event.height), master=self)
        self.itemconfigure(self.wood_item, image=self.wood_image)


class ModeCard(tk.Canvas):
    def __init__(self, parent, column, title, description, caption, command):
        super().__init__(parent, bg=PANEL, bd=0, highlightthickness=0, cursor="hand2", takefocus=True)
        self.column = column
        self.command = command
        self.art = parent.art
        self.photo = None
        self.art_item = self.create_image(0, 0, anchor="nw")
        self.title = self.create_text(0, 0, text=title, fill=TEXT)
        self.description = self.create_text(0, 0, text=description, fill=MUTED, justify="center")
        self.caption = self.create_text(0, 0, text=caption, fill="#30200e")
        self.outline = self.create_rectangle(0, 0, 0, 0, outline="", width=2)
        self.bind("<Configure>", self.resize)
        self.bind("<Destroy>", self.release_photo)
        self.bind("<Enter>", lambda _: self.highlight(True))
        self.bind("<Leave>", lambda _: self.highlight(False))
        self.bind("<FocusOut>", lambda _: self.highlight(False))
        self.bind("<FocusIn>", lambda _: self.highlight(True))
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<Return>", lambda _: self.invoke())
        self.bind("<space>", lambda _: self.invoke())

    def release_photo(self, _event):
        self.photo = None

    def resize(self, event):
        w, h = event.width, event.height
        if w < 100 or h < 100:
            return
        self.photo = ImageTk.PhotoImage(self.art.card(self.column, w, h), master=self)
        self.itemconfigure(self.art_item, image=self.photo)
        scale = min(w/379, h/389)
        for item, y, size, weight in ((self.title, .59, 34, "bold"), (self.description, .695, 17, "normal"),
                                     (self.caption, .858, 20, "bold")):
            self.coords(item, w/2, h*y)
            self.itemconfigure(item, font=(FONT, -max(12, round(size*scale)), weight), width=w*.93)
        self.coords(self.outline, 2, 2, w-2, h-2)

    def highlight(self, active):
        self.itemconfigure(self.outline, outline="#f8d897" if active else "")
        self.itemconfigure(self.caption, fill="#130c05" if active else "#30200e")

    def release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        self.command()


class MainMenu(WoodSurface):
    def __init__(self, app):
        super().__init__(app.root, app.art)
        self.title = self.create_text(0, 0, text="主選單", fill=TEXT, anchor="w")
        self.subtitle = self.create_text(0, 0, text="請選擇遊戲模式", fill=ACCENT, anchor="w")
        self.guide_button = app.button(self, "？  使用教學", app.show_guide)
        self.guide_button.configure(fg=TEXT, highlightbackground=BRASS, highlightcolor=ACCENT,
                                    highlightthickness=1, padx=app.px(20))
        modes = (
            ("棋局對弈", "選擇棋色與難度，和電腦對弈。", "進入對弈  →", app.show_play),
            ("殘局練習", "隨機練習強制將殺與有利換子。", "開始練習  →", app.show_endgame),
            ("棋局復盤", "匯入棋譜或自行擺譜，試走其他路線。", "進入復盤  →", app.show_replay),
        )
        self.cards = [ModeCard(self, i, *mode) for i, mode in enumerate(modes)]

    def resize(self, event):
        super().resize(event)
        w, h = event.width, event.height
        scale = min(w/1344, h/682)
        if scale < .25:
            return
        x, y = (w-1186*scale)/2, (h-682*scale)/2
        self.coords(self.title, x, y+103*scale)
        self.coords(self.subtitle, x, y+155*scale)
        self.itemconfigure(self.title, font=(FONT, -round(51*scale), "bold"))
        self.itemconfigure(self.subtitle, font=(FONT, -round(21*scale)))
        self.guide_button.place(x=round(w-x), y=round(y+155*scale), anchor="e")
        for index, card in enumerate(self.cards):
            card.place(x=round(x+index*403.5*scale), y=round(y+218*scale),
                       width=round(379*scale), height=round(389*scale))
