"""Generate endgame drills and prove their solutions against legal replies."""
from dataclasses import dataclass
from random import Random

import chess
from brilliant import VALUES, captured_value

MIN_GAIN = 150
MATE_LIMIT = 5
TRADE_LIMIT = 3


class SearchLimit(Exception):
    pass


def material(board, color):
    return sum(value * (len(board.pieces(piece, color)) - len(board.pieces(piece, not color)))
               for piece, value in VALUES.items())


class SolutionSearch:
    """Bounded minimax for checkmate or an improvement in the material balance."""

    def __init__(self, attacker, target=None, cancelled=lambda: False, budget=140_000):
        self.attacker = attacker
        self.target = target
        self.cancelled = cancelled
        self.budget = budget
        self.memo = {}

    def move_value(self, board, move):
        promotion = VALUES[move.promotion] - VALUES[chess.PAWN] if move.promotion else 0
        return captured_value(board, move) + promotion

    def ordered_moves(self, board):
        moves = list(board.legal_moves)
        if self.target is not None:
            moves.sort(key=lambda move: self.move_value(board, move), reverse=True)
        elif board.turn == self.attacker:
            king = board.king(not self.attacker)
            moves.sort(key=lambda move: (not board.is_capture(move), chess.square_distance(move.to_square, king)))
        else:
            moves.sort(key=lambda move: not board.is_capture(move))
        return moves

    def wins(self, board, plies, balance, captured=False):
        if self.cancelled():
            raise SearchLimit
        # All drills start with no castling rights, and search is at most nine plies.
        key = (board.pawns, board.knights, board.bishops, board.rooks, board.queens, board.kings,
               board.occupied_co[chess.WHITE], board.turn, board.ep_square, plies, captured)
        if key not in self.memo:
            self.budget -= 1
            if self.budget < 0:
                raise SearchLimit
            self.memo[key] = self._prove(board, plies, balance, captured)
        return self.memo[key]

    def _prove(self, board, plies, balance, captured):
        attacking = board.turn == self.attacker
        if plies == 0:
            if self.target is None:
                return not attacking and board.is_checkmate()
            return captured and balance >= self.target and not board.is_insufficient_material() and (
                any(board.generate_legal_moves()) or (not attacking and board.is_check()))

        moves = self.ordered_moves(board)
        if not moves:
            return not attacking and board.is_check() and (self.target is None or (captured and balance >= self.target))
        if self.target is not None and not attacking and plies == 1:
            if not captured or balance - self.move_value(board, moves[0]) < self.target:
                return False
        return (any if attacking else all)(self.try_move(board, move, plies, balance, captured) for move in moves)

    def try_move(self, board, move, plies, balance, captured):
        if self.target is not None:
            value = self.move_value(board, move)
            captured = captured or (board.turn == self.attacker and board.is_capture(move))
            balance += value if board.turn == self.attacker else -value
        board.push(move)
        try:
            return self.wins(board, plies - 1, balance, captured)
        finally:
            board.pop()

    def recommendation(self, board, plies, balance, captured):
        return next((move for move in self.ordered_moves(board) if self.try_move(board, move, plies, balance, captured)), None)

    def defense(self, board, plies, balance, captured):
        moves = self.ordered_moves(board)
        # Select a reply that makes the player use the most moves to reach the goal.
        for shorter in range(plies - 2, 0, -2):
            for move in moves:
                if not self.try_move(board, move, shorter, balance, captured):
                    return move
        return moves[0] if moves else None


@dataclass(frozen=True)
class Puzzle:
    kind: str
    fen: str
    moves: int

    @property
    def target(self):
        if self.kind == "trade":
            board = chess.Board(self.fen)
            return material(board, board.turn) + MIN_GAIN
        return None


def _plies(kind, moves):
    return 2 * moves - (kind == "mate")


def shortest_solution(board, kind, cancelled=lambda: False, budget=7_000):
    balance = material(board, board.turn)
    target = balance + MIN_GAIN if kind == "trade" else None
    search = SolutionSearch(board.turn, target, cancelled, budget)
    limit = MATE_LIMIT if kind == "mate" else TRADE_LIMIT
    for moves in range(1, limit + 1):
        if search.wins(board, _plies(kind, moves), balance):
            return moves
    return None


def _orient(board, rng):
    # File reflection and color reversal preserve pawn directions and legality.
    if rng.getrandbits(1):
        board.apply_transform(chess.flip_horizontal)
    return board.mirror() if rng.getrandbits(1) else board


def _variation(board, rng):
    color = rng.choice(chess.COLORS)
    piece_type = rng.choice((chess.PAWN, chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK))
    occupied = list(board.pieces(piece_type, color))
    empty = list(~chess.SquareSet(board.occupied))
    if piece_type == chess.PAWN:
        empty = [square for square in empty if 1 <= chess.square_rank(square) <= 6]
    if occupied and rng.getrandbits(1):
        board.remove_piece_at(rng.choice(occupied))
    board.set_piece_at(rng.choice(empty), chess.Piece(piece_type, color))
    return board


def generate_puzzle(kind="random", rng=None, excluded=None, cancelled=lambda: False):
    rng = rng or Random()
    if kind == "random":
        kind = rng.choice(("mate", "trade"))
    if kind not in PUZZLE_SEEDS:
        raise ValueError("Unknown endgame puzzle type")
    fen, count = rng.choice(PUZZLE_SEEDS[kind])
    for _ in range(6):
        if cancelled():
            raise SearchLimit
        board = _orient(_variation(chess.Board(fen), rng), rng)
        if board.fen() == excluded or not board.is_valid() or board.is_check() or board.is_game_over():
            continue
        try:
            moves = shortest_solution(board, kind, cancelled)
        except SearchLimit:
            continue
        if moves == count:
            return Puzzle(kind, board.fen(), moves)
    if cancelled():
        raise SearchLimit
    board = _orient(chess.Board(fen), rng)
    if board.fen() == excluded:
        board = board.mirror()
    return Puzzle(kind, board.fen(), count)


def check_move(board, move, puzzle, remaining, cancelled=lambda: False):
    """Return an acceptance and the strongest delaying reply without changing the board."""
    search = SolutionSearch(board.turn, puzzle.target, cancelled)
    plies = _plies(puzzle.kind, remaining)
    balance = material(board, board.turn)
    captured = puzzle.kind == "trade" and _has_player_capture(board)
    if not search.try_move(board, move, plies, balance, captured):
        return False, None
    captured = captured or (puzzle.kind == "trade" and board.is_capture(move))
    balance += search.move_value(board, move)
    board.push(move)
    try:
        return True, search.defense(board, plies - 1, balance, captured)
    finally:
        board.pop()


def puzzle_hint(board, puzzle, remaining, cancelled=lambda: False):
    search = SolutionSearch(board.turn, puzzle.target, cancelled)
    captured = puzzle.kind == "trade" and _has_player_capture(board)
    return search.recommendation(board, _plies(puzzle.kind, remaining), material(board, board.turn), captured)


def _has_player_capture(board):
    player = board.turn
    past = board.copy()
    while past.move_stack:
        move = past.pop()
        if past.turn == player and past.is_capture(move):
            return True
    return False


# Base positions and their shortest solutions. The solver rechecks generated variations.
PUZZLE_SEEDS = {
    "mate": (
        ("k3K3/Pp6/1p6/N7/4Q3/8/8/8 w - - 0 1", 1),
        ("k7/rp3B1Q/8/8/5K2/8/8/8 w - - 0 1", 1),
        ("1B4k1/8/8/8/1K6/2pQ4/8/8 w - - 0 1", 2),
        ("kN6/p7/8/KR6/8/8/8/8 w - - 0 1", 2),
        ("3K3k/5pRn/7p/8/8/8/8/7Q w - - 0 1", 2),
        ("k7/1Np5/8/5K2/8/8/2Q5/8 w - - 0 1", 3),
        ("k1r1Q3/8/1p3K2/6B1/8/8/8/8 w - - 0 1", 3),
        ("1k6/p7/3KQ3/2P5/7n/8/4N3/8 w - - 0 1", 3),
        ("4K2k/6p1/8/8/N7/8/p7/4R3 w - - 0 1", 3),
        ("kB6/2pK4/p7/1B6/8/8/3N4/8 w - - 0 1", 4),
        ("8/k2N4/8/4K3/6p1/8/1R6/8 w - - 0 1", 4),
        ("1K6/n7/1k1nR3/6R1/8/8/8/8 w - - 0 1", 4),
        ("6K1/6P1/7k/4N1p1/R7/4p3/8/8 w - - 0 1", 4),
        ("1K6/n5p1/1k1nR3/6R1/8/8/8/8 w - - 0 1", 5),
    ),
    "trade": (
        ("b6r/8/4K3/7k/8/8/2Q5/4B3 w - - 0 1", 2),
        ("5r2/1P6/8/PQ6/8/6p1/2K5/4k3 w - - 0 1", 2),
        ("3K4/3P4/8/8/4Q3/8/2b2r2/2k5 w - - 0 1", 2),
        ("4R3/3N4/1r3n2/1k6/8/8/B7/7K w - - 0 1", 2),
        ("3Q4/7r/8/8/1n1K1k2/5P2/8/8 w - - 0 1", 2),
        ("8/6rB/1bk5/8/8/5R2/4K1B1/8 w - - 0 1", 2),
        ("3qk3/5R1N/8/5N2/3b4/4p3/2K5/8 w - - 0 1", 2),
        ("K7/8/3N1R2/8/1r6/3p4/N1p5/4k3 w - - 0 1", 3),
        ("3B4/8/8/5q1k/2Q5/b6p/8/6K1 w - - 0 1", 3),
        ("8/8/7Q/8/3rk2K/8/4P2n/8 w - - 0 1", 3),
    ),
}
