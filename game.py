"""Chess rules and portable saved games, independent of the desktop UI."""
from dataclasses import dataclass, field
from datetime import datetime
import chess
import chess.pgn


@dataclass
class Game:
    board: chess.Board = field(default_factory=chess.Board)
    human: chess.Color = chess.WHITE
    result_override: str | None = None
    reason: str = ""

    @property
    def result(self):
        outcome = self.board.outcome()
        return self.result_override or (outcome.result() if outcome else "*")

    @property
    def human_turn(self):
        return self.result == "*" and self.board.turn == self.human

    def move(self, move):
        if self.result != "*" or move not in self.board.legal_moves:
            raise ValueError("Illegal move")
        self.board.push(move)

    def undo(self):
        self.result_override = None
        self.reason = ""
        if self.board.move_stack:
            self.board.pop()
            if self.board.turn != self.human and self.board.move_stack:
                self.board.pop()

    def resign(self):
        self.result_override = "0-1" if self.human else "1-0"
        self.reason = "你已認輸"

    def claim_draw(self):
        if not self.board.can_claim_draw() or self.result != "*":
            return False
        self.result_override = "1/2-1/2"
        self.reason = "依三次重複局面或五十回合規則宣告和棋"
        return True

    def to_dict(self):
        return {"moves": [m.uci() for m in self.board.move_stack],
                "human": "white" if self.human else "black",
                "result": self.result_override, "reason": self.reason}

    @classmethod
    def from_dict(cls, data):
        if data["human"] not in ("white", "black"):
            raise ValueError("Invalid side")
        game = cls(human=data["human"] == "white")
        for uci in data["moves"]:
            game.move(chess.Move.from_uci(uci))
        if data.get("result") not in (None, "1-0", "0-1", "1/2-1/2"):
            raise ValueError("Invalid result")
        game.result_override = data.get("result")
        game.reason = str(data.get("reason", ""))
        return game

    def pgn(self):
        pgn = chess.pgn.Game.from_board(self.board)
        pgn.headers.update({"Event": "Chess Desk", "Site": "Offline",
                            "Date": datetime.now().strftime("%Y.%m.%d"),
                            "White": "Player" if self.human else "Stockfish",
                            "Black": "Stockfish" if self.human else "Player",
                            "Result": self.result})
        return str(pgn) + "\n"


def square_at(col, row, white_bottom=True):
    if not (0 <= col < 8 and 0 <= row < 8):
        return None
    return chess.square(col if white_bottom else 7-col,
                        7-row if white_bottom else row)
