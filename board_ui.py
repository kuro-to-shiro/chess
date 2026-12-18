"""Shared board rendering for play, replay, and endgame drills."""
import chess
from desk_theme import BG, BRASS, MUTED
from game import square_at

LIGHT = "#f0dfba"
DARK = "#66866b"
MOVE_BADGES = {
    "Brilliant": ("!!", "#26b9c1", "#102a2d"),
    "最佳": ("★", "#66ad62", "#ffffff"),
    "很好": ("✓", "#83b77a", "#152330"),
    "尚可": ("○", "#72aebd", "#152330"),
    "不精確": ("?!", "#edc45c", "#352810"),
    "失誤": ("?", "#e59944", "#352410"),
    "嚴重失誤": ("??", "#d95e58", "#ffffff"),
    "錯失將殺": ("×", "#a87cbd", "#ffffff"),
    "被迫敗勢": ("—", "#6f8194", "#ffffff"),
    "待確認": ("…", "#6f8194", "#ffffff"),
}


def draw_position(c, board, white_bottom, selected):
    c.delete("move-grade", "best-arrow")
    width, height = c.winfo_width(), c.winfo_height()
    size = max(1, min((width-56)//8, (height-52)//8))
    ox, oy = (width-8*size)//2, (height-8*size)//2
    last = board.peek() if board.move_stack else None
    picture = (size, ox, oy, white_bottom, selected, board.fen(en_passant="fen"), last)
    if getattr(c, "position_picture", None) == picture:
        return size, (ox, oy)
    c.position_picture = picture
    c.delete("position")
    c.create_rectangle(ox-4, oy-4, ox+8*size+4, oy+8*size+4,
                       outline=BRASS, width=2, tags="position")
    targets = {m.to_square for m in board.legal_moves if m.from_square == selected}
    king = board.king(board.turn) if board.is_check() else None
    for row in range(8):
        for col in range(8):
            square = square_at(col, row, white_bottom)
            x, y = ox+col*size, oy+row*size
            color = LIGHT if (row+col)%2 == 0 else DARK
            if last and square in (last.from_square, last.to_square):
                color = "#d2cf8c" if (row+col)%2 == 0 else "#a2ad6f"
            if square == king:
                color = "#c77870"
            if square == selected:
                color = "#e0bc6d"
            c.create_rectangle(x, y, x+size, y+size, fill=color, outline=color, tags="position")
            piece = board.piece_at(square)
            if piece:
                # Solid silhouette plus an outlined white glyph gives both colors contrast.
                symbol = chess.Piece(piece.piece_type, chess.WHITE).unicode_symbol()
                solid = chess.Piece(piece.piece_type, chess.BLACK).unicode_symbol()
                cx, cy = x+size/2, y+size/2
                font = ("Segoe UI Symbol", -int(size*.79))
                c.create_text(cx, cy, text=solid, font=font, fill="#fff9ec" if piece.color else "#152330", tags="position")
                if piece.color:
                    c.create_text(cx, cy, text=symbol, font=font, fill="#233441", tags="position")
            if square in targets:
                if piece or board.is_en_passant(chess.Move(selected, square)):
                    c.create_oval(x+4, y+4, x+size-4, y+size-4, outline="#375957", width=4, tags="position")
                else:
                    r = size*.09
                    c.create_oval(x+size/2-r, y+size/2-r, x+size/2+r, y+size/2+r, fill="#486963", outline="", tags="position")
    for i in range(8):
        sq = square_at(i, 7, white_bottom)
        c.create_text(ox+(i+.5)*size, oy+8*size+16, text=chess.FILE_NAMES[chess.square_file(sq)],
                      fill=MUTED, font=("Segoe UI", 10), tags="position")
        sq = square_at(0, i, white_bottom)
        c.create_text(ox-16, oy+(i+.5)*size, text=str(chess.square_rank(sq)+1),
                      fill=MUTED, font=("Segoe UI", 10), tags="position")
    return size, (ox, oy)


def draw_badge(canvas, square, white_bottom, size, origin, ply, style):
    symbol, color, foreground = style
    file, rank = chess.square_file(square), chess.square_rank(square)
    col = file if white_bottom else 7-file
    row = 7-rank if white_bottom else rank
    radius = min(23, max(10, size*.18), size*.43)
    x = origin[0]+(col+1)*size-radius-2
    y = origin[1]+row*size+radius+2
    tags = ("move-grade", f"grade-ply-{ply}")
    canvas.create_oval(x-radius+1, y-radius+2, x+radius+1, y+radius+2,
                            fill=BG, outline=BG, tags=tags)
    canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                            fill=color, outline="#f7f3e9", width=1.5, tags=tags)
    canvas.create_text(x, y, text=symbol, fill=foreground,
                            font=("Segoe UI Symbol", -max(1, int(radius*1.22)), "bold"),
                            tags=(*tags, "move-grade-symbol"))


def draw_best_arrow(canvas, board, move, white_bottom, size, origin):
    def center(square):
        file, rank = chess.square_file(square), chess.square_rank(square)
        col, row = (file, 7-rank) if white_bottom else (7-file, rank)
        return origin[0]+(col+.5)*size, origin[1]+(row+.5)*size

    start = center(move.from_square)
    end = center(move.to_square)
    points = [start]
    if board.piece_type_at(move.from_square) == chess.KNIGHT:
        x, y = start
        target_x, target_y = end
        # Follow the two-square leg before making the one-square turn.
        points.append((target_x, y) if abs(target_x-x) > abs(target_y-y) else (x, target_y))
    points.append(end)
    x, y = start
    following_x, following_y = points[1]
    dx, dy = following_x-x, following_y-y
    distance = (dx*dx+dy*dy)**.5
    points[0] = (x+dx*size*.17/distance, y+dy*size*.17/distance)
    coordinates = [value for point in points for value in point]
    width = max(3, size*.115)
    for color, stroke in (("#355d45", width+2), ("#b5efaa", width)):
        canvas.create_line(*coordinates, fill=color, width=stroke, arrow="last", joinstyle="round",
                           capstyle="round", arrowshape=(width*1.25, width*2, width*.75), tags=("best-arrow",))

