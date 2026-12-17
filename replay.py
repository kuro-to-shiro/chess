"""Recorded main line and an in-memory variation for the replay workspace."""
from dataclasses import dataclass, field
from io import StringIO

import chess
import chess.pgn


def read_pgn(text, *, allow_empty=False):
    stream = StringIO(text.lstrip("\ufeff"))
    games = []
    while (game := chess.pgn.read_game(stream)) is not None:
        if game.errors:
            raise ValueError(str(game.errors[0]))
        board = game.board()
        if type(board) is not chess.Board or board.chess960 or not board.is_valid():
            raise ValueError("棋譜需為有效的標準西洋棋局面。")
        moves = list(game.mainline_moves())
        if not allow_empty and not moves and "FEN" not in game.headers:
            raise ValueError("棋譜中找不到走法或起始局面。")
        games.append(ReplayGame(board, moves, dict(game.headers)))
    if not games:
        raise ValueError("檔案中找不到可匯入的 PGN 棋局。")
    return games


@dataclass
class ReplayGame:
    start: chess.Board = field(default_factory=chess.Board)
    main: list[chess.Move] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    cursor: int = field(init=False)
    branch: list[chess.Move] = field(default_factory=list, init=False)
    branch_cursor: int = field(default=0, init=False)
    board: chess.Board = field(init=False)

    def __post_init__(self):
        self.goto_main(len(self.main))

    def position(self, line, index):
        board = self.start.copy(stack=False)
        moves = self.main[:self.cursor] + self.branch[:index] if line == "branch" else self.main[:index]
        for move in moves:
            board.push(move)
        return board

    def goto_main(self, index):
        self.branch.clear()
        self.branch_cursor = 0
        self.cursor = index
        self.board = self.position("main", index)

    def goto_branch(self, index):
        self.branch_cursor = index
        self.board = self.position("branch", index)

    def play(self, move):
        """Return the line changed, or None when following an existing move."""
        if move not in self.board.legal_moves:
            raise ValueError("Illegal move")
        if self.branch:
            if self.branch_cursor < len(self.branch) and self.branch[self.branch_cursor] == move:
                self.goto_branch(self.branch_cursor + 1)
                return None
            del self.branch[self.branch_cursor:]
            self.branch.append(move)
            self.branch_cursor += 1
            changed = "branch"
        elif self.cursor < len(self.main):
            if self.main[self.cursor] == move:
                self.goto_main(self.cursor + 1)
                return None
            self.branch.append(move)
            self.branch_cursor = 1
            changed = "branch"
        else:
            self.main.append(move)
            self.cursor += 1
            self.headers.pop("Result", None)
            changed = "main"
        self.board.push(move)
        return changed

    @property
    def can_undo(self):
        return bool(self.branch_cursor or (not self.branch and self.main and self.cursor == len(self.main)))

    def undo(self):
        if self.branch_cursor:
            del self.branch[self.branch_cursor-1:]
            self.goto_branch(len(self.branch))
            return "branch"
        if self.can_undo:
            self.main.pop()
            self.headers.pop("Result", None)
            self.goto_main(len(self.main))
            return "main"
        return None

    def pgn(self):
        board = self.position("main", len(self.main))
        game = chess.pgn.Game()
        game.headers.update(self.headers)
        game.setup(self.start)
        node = game
        for move in self.main:
            node = node.add_variation(move)
        game.headers["Result"] = self.headers.get("Result", board.result())
        return str(game) + "\n"
