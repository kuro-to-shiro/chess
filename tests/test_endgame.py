from random import Random
import unittest

import chess

from endgame import (
    MATE_LIMIT, PUZZLE_SEEDS, TRADE_LIMIT, Puzzle, SearchLimit,
    check_move, generate_puzzle, material, puzzle_hint, shortest_solution,
)


class EndgameTest(unittest.TestCase):
    def play_solution(self, puzzle):
        board = chess.Board(puzzle.fen)
        capture = False
        for remaining in range(puzzle.moves, 0, -1):
            hint = puzzle_hint(board, puzzle, remaining)
            self.assertIn(hint, board.legal_moves)
            capture |= board.is_capture(hint)
            before = board.fen()
            accepted, reply = check_move(board, hint, puzzle, remaining)
            self.assertTrue(accepted)
            self.assertEqual(board.fen(), before)
            board.push(hint)
            if reply is not None:
                self.assertIn(reply, board.legal_moves)
                board.push(reply)
            if board.is_checkmate():
                break
        return board, capture

    def test_multi_piece_mate_plays_through_five_moves(self):
        fen, moves = PUZZLE_SEEDS['mate'][-1]
        puzzle = Puzzle('mate', fen, moves)
        board = chess.Board(fen)
        self.assertGreater(len(board.piece_map()), 6)
        self.assertEqual(shortest_solution(board, 'mate', budget=140_000), MATE_LIMIT)
        finished, _ = self.play_solution(puzzle)
        self.assertTrue(finished.is_checkmate())
        self.assertEqual(len(finished.move_stack), 2 * MATE_LIMIT - 1)

    def test_non_mating_legal_move_is_rejected_in_mate_in_one(self):
        fen, moves = PUZZLE_SEEDS['mate'][0]
        puzzle = Puzzle('mate', fen, moves)
        board = chess.Board(fen)
        quiet_move = next(move for move in board.legal_moves if not board.gives_check(move))
        self.assertEqual(check_move(board, quiet_move, puzzle, 1), (False, None))

    def test_trade_allows_preparation_but_cannot_be_solved_in_one_move(self):
        for fen, moves in (PUZZLE_SEEDS['trade'][0], PUZZLE_SEEDS['trade'][-1]):
            with self.subTest(moves=moves):
                puzzle = Puzzle('trade', fen, moves)
                board = chess.Board(fen)
                self.assertIsNone(puzzle_hint(board, puzzle, 1))
                setup = puzzle_hint(board, puzzle, moves)
                self.assertFalse(board.is_capture(setup))
                finished, capture = self.play_solution(puzzle)
                self.assertTrue(capture)
                self.assertGreaterEqual(material(finished, board.turn), puzzle.target)

    def test_promotion_alone_does_not_complete_a_trade(self):
        board = chess.Board('k7/4P3/8/4K3/8/8/8/8 w - - 0 1')
        puzzle = Puzzle('trade', board.fen(), 1)
        self.assertEqual(check_move(board, chess.Move.from_uci('e7e8q'), puzzle, 1), (False, None))

    def test_random_puzzles_are_legal_and_avoid_immediate_repeats(self):
        for kind in ('mate', 'trade'):
            with self.subTest(kind=kind):
                first = generate_puzzle(kind, Random(0))
                second = generate_puzzle(kind, Random(0), excluded=first.fen)
                self.assertNotEqual(first.fen, second.fen)
                for puzzle in (first, second):
                    board = chess.Board(puzzle.fen)
                    self.assertTrue(board.is_valid())
                    self.assertGreaterEqual(len(board.piece_map()), 5)
                    if kind == 'trade':
                        self.assertIn(puzzle.moves, range(2, TRADE_LIMIT + 1))
                    self.assertIsNotNone(puzzle_hint(board, puzzle, puzzle.moves))

    def test_cancelled_generation_stops(self):
        with self.assertRaises(SearchLimit):
            generate_puzzle('mate', Random(0), cancelled=lambda: True)
