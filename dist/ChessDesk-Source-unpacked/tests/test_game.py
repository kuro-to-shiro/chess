import io
import unittest
import chess
import chess.pgn
from game import Game, square_at


class RulesTests(unittest.TestCase):
    def test_initial_move_count_and_illegal_move(self):
        game = Game()
        self.assertEqual(game.board.legal_moves.count(), 20)
        with self.assertRaises(ValueError):
            game.move(chess.Move.from_uci("e2e5"))

    def test_castle(self):
        game = Game(board=chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"))
        game.move(chess.Move.from_uci("e1g1"))
        self.assertEqual(game.board.piece_at(chess.F1), chess.Piece(chess.ROOK, chess.WHITE))
        self.assertEqual(game.board.king(chess.WHITE), chess.G1)

    def test_cannot_castle_through_check(self):
        game = Game(board=chess.Board("k4r2/8/8/8/8/8/8/4K2R w K - 0 1"))
        with self.assertRaises(ValueError):
            game.move(chess.Move.from_uci("e1g1"))

    def test_en_passant(self):
        game = Game()
        for move in ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"]:
            game.move(chess.Move.from_uci(move))
        self.assertIsNone(game.board.piece_at(chess.D5))
        self.assertEqual(game.board.piece_at(chess.D6).piece_type, chess.PAWN)

    def test_all_promotions(self):
        for suffix, kind in [("q", chess.QUEEN), ("r", chess.ROOK), ("b", chess.BISHOP), ("n", chess.KNIGHT)]:
            game = Game(board=chess.Board("7k/P7/8/8/8/8/8/7K w - - 0 1"))
            game.move(chess.Move.from_uci("a7a8"+suffix))
            self.assertEqual(game.board.piece_at(chess.A8).piece_type, kind)

    def test_checkmate_and_no_moves_after_end(self):
        game = Game()
        for move in ["f2f3", "e7e5", "g2g4", "d8h4"]:
            game.move(chess.Move.from_uci(move))
        self.assertEqual(game.result, "0-1")
        self.assertFalse(game.human_turn)
        with self.assertRaises(ValueError):
            game.move(chess.Move.from_uci("a2a3"))

    def test_stalemate(self):
        game = Game(board=chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))
        self.assertEqual(game.result, "1/2-1/2")

    def test_repetition_claim_and_save_stack(self):
        game = Game()
        for move in ["g1f3", "g8f6", "f3g1", "f6g8"]*2:
            game.move(chess.Move.from_uci(move))
        restored = Game.from_dict(game.to_dict())
        self.assertTrue(restored.board.can_claim_threefold_repetition())
        self.assertTrue(restored.claim_draw())
        self.assertEqual(restored.result, "1/2-1/2")

    def test_undo_human_white_and_inflight_reply(self):
        game = Game()
        game.move(chess.Move.from_uci("e2e4"))
        game.undo()
        self.assertEqual(game.board.fen(), chess.STARTING_FEN)
        game.move(chess.Move.from_uci("e2e4"))
        game.move(chess.Move.from_uci("e7e5"))
        game.undo()
        self.assertEqual(game.board.fen(), chess.STARTING_FEN)

    def test_black_undo_and_resign_roundtrip(self):
        game = Game(human=chess.BLACK)
        for move in ["e2e4", "e7e5", "g1f3"]:
            game.move(chess.Move.from_uci(move))
        game.undo()
        self.assertEqual(len(game.board.move_stack), 1)
        self.assertTrue(game.human_turn)
        game.resign()
        self.assertEqual(Game.from_dict(game.to_dict()).result, "1-0")

    def test_pgn_export(self):
        game = Game(human=chess.BLACK)
        game.move(chess.Move.from_uci("e2e4"))
        game.resign()
        exported = chess.pgn.read_game(io.StringIO(game.pgn()))
        self.assertEqual(exported.headers["Result"], "1-0")
        self.assertEqual(exported.headers["Black"], "Player")
        self.assertEqual(list(exported.mainline_moves()), game.board.move_stack)

    def test_coordinates_both_orientations(self):
        self.assertEqual(square_at(0, 0, True), chess.A8)
        self.assertEqual(square_at(0, 0, False), chess.H1)
        self.assertEqual(square_at(7, 7, False), chess.A8)
        self.assertIsNone(square_at(-1, 0))
        self.assertIsNone(square_at(8, 0))


if __name__ == "__main__":
    unittest.main()
