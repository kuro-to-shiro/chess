import unittest

import chess
from replay import ReplayGame, read_pgn


def play(game, *san_moves):
    for san in san_moves:
        game.play(game.board.parse_san(san))


class ReplayTests(unittest.TestCase):
    def test_both_players_follow_the_main_line_until_a_different_move(self):
        game = ReplayGame()
        play(game, "e4", "e5", "Nf3")
        saved = game.pgn()
        game.goto_main(0)
        play(game, "e4")
        self.assertFalse(game.board.turn)
        self.assertFalse(game.branch)
        play(game, "c5", "Nc3")
        self.assertEqual([move.uci() for move in game.branch], ["c7c5", "b1c3"])
        self.assertEqual(game.pgn(), saved)
        game.goto_main(1)
        self.assertFalse(game.branch)
        self.assertEqual(game.board.peek().uci(), "e2e4")
        game.goto_main(len(game.main))
        self.assertEqual(game.board.peek().uci(), "g1f3")

    def test_undo_keeps_main_line_when_trying_a_branch(self):
        game = ReplayGame()
        play(game, "e4", "e5", "Nf3")
        game.goto_main(1)
        self.assertIsNone(game.undo())
        play(game, "c5", "Nf3", "Nc6")
        game.goto_branch(1)
        play(game, "Nc3")
        self.assertEqual(len(game.branch), 2)
        self.assertEqual(game.undo(), "branch")
        self.assertEqual(game.undo(), "branch")
        self.assertEqual(len(game.main), 3)
        self.assertEqual(game.board.peek().uci(), "e2e4")
        game.goto_main(len(game.main))
        self.assertEqual(game.undo(), "main")
        self.assertEqual(len(game.main), 2)

    def test_pgn_imports_multiple_games_only_main_lines_and_respects_set_up(self):
        pgn = ('[White "White A"]\n\n1. e4 (1. d4 d5) e5 *\n\n'
               '[White "White B"]\n[SetUp "1"]\n[FEN "7k/8/8/8/8/8/7p/K7 b - - 0 22"]\n\n22... h1=Q+ *')
        first, second = read_pgn(pgn)
        self.assertEqual([m.uci() for m in first.main], ["e2e4", "e7e5"])
        self.assertEqual(second.start.fullmove_number, 22)
        self.assertFalse(second.start.turn)
        self.assertEqual(second.board.piece_at(chess.H1), chess.Piece(chess.QUEEN, chess.BLACK))
        self.assertEqual(read_pgn(second.pgn())[0].board.fen(), second.board.fen())
        self.assertEqual(read_pgn(second.pgn())[0].headers["White"], "White B")

    def test_rejects_invalid_position_or_unrecognized_file(self):
        with self.assertRaises(ValueError):
            read_pgn("not a game")
        with self.assertRaises(ValueError):
            read_pgn('[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n\n*')


if __name__ == "__main__":
    unittest.main()
