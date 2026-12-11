# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Legal move facts in Turkish; run with python -m unittest chessbot.test_move_text."""
from __future__ import annotations

import unittest
from functools import partial

import chess

from .move_text import explain_move as localized_explain_move

explain_move = partial(localized_explain_move, language="tr")


class MoveExplanationTests(unittest.TestCase):
    def test_nxf7_explains_the_actual_knight_and_captured_pawn(self):
        board = chess.Board()
        for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Na5"):
            board.push_san(san)
        self.assertEqual(board.san(chess.Move.from_uci("g5f7")), "Nxf7")
        self.assertEqual(explain_move(board.fen(), "g5f7"),
                         "g5 karesindeki atı f7 karesine oyna. Rakibin piyonunu alırsın.")

    def test_quiet_moves_name_each_piece_and_both_squares(self):
        fen = "7k/8/8/8/8/8/8/RNBQK3 w - - 0 1"
        cases = [(chess.STARTING_FEN, "e2e4", "piyonu"),
                 (fen, "b1c3", "atı"), (fen, "c1f4", "fili"),
                 (fen, "a1a4", "kaleyi"), (fen, "d1d3", "veziri"),
                 (fen, "e1f2", "şahı")]
        for position, uci, piece in cases:
            with self.subTest(move=uci):
                self.assertEqual(explain_move(position, uci),
                                 f"{uci[:2]} karesindeki {piece} {uci[2:4]} karesine oyna.")

    def test_capture_names_the_enemy_piece_without_claiming_net_gain(self):
        for kind, noun in ((chess.PAWN, "piyonunu"), (chess.KNIGHT, "atını"),
                           (chess.BISHOP, "filini"), (chess.ROOK, "kalesini"),
                           (chess.QUEEN, "vezirini")):
            with self.subTest(piece=kind):
                board = chess.Board(None)
                for square, piece in ((chess.A1, chess.Piece(chess.KING, chess.WHITE)),
                                      (chess.H8, chess.Piece(chess.KING, chess.BLACK)),
                                      (chess.D4, chess.Piece(chess.KNIGHT, chess.WHITE)),
                                      (chess.F5, chess.Piece(kind, chess.BLACK))):
                    board.set_piece_at(square, piece)
                self.assertEqual(explain_move(board.fen(), "d4f5"),
                                 f"d4 karesindeki atı f5 karesine oyna. Rakibin {noun} alırsın.")

    def test_black_capture_uses_the_same_point_of_view(self):
        fen = "7k/8/8/4p3/5N2/8/8/K7 b - - 0 1"
        self.assertEqual(explain_move(fen, "e5f4"),
                         "e5 karesindeki piyonu f4 karesine oyna. Rakibin atını alırsın.")

    def test_en_passant_identifies_the_pawn_beside_the_destination(self):
        for sans, uci, square in ((["e4", "a6", "e5", "d5"], "e5d6", "d5"),
                                  (["a3", "e5", "d4", "e4", "f4"], "e4f3", "f4")):
            with self.subTest(move=uci):
                board = chess.Board()
                for san in sans:
                    board.push_san(san)
                text = explain_move(board.fen(), uci)
                self.assertIn(f"Geçerken alma ile {square} karesindeki piyonu alırsın.", text)
                self.assertIn(f"{uci[2:]} karesine oyna.", text)

    def test_both_castling_sides_and_colors_include_rook_movement(self):
        for turn, rank in (("w", "1"), ("b", "8")):
            fen = f"r3k2r/8/8/8/8/8/8/R3K2R {turn} KQkq - 0 1"
            for target, label, rook_from, rook_to in (("g", "Kısa", "h", "f"),
                                                       ("c", "Uzun", "a", "d")):
                with self.subTest(turn=turn, castle=label):
                    self.assertEqual(explain_move(fen, f"e{rank}{target}{rank}"),
                                     f"{label} rok yap: şah e{rank} → {target}{rank}, "
                                     f"kale {rook_from}{rank} → {rook_to}{rank}.")

    def test_capture_promotion_and_check_are_all_explained(self):
        fen = "1r5k/P7/8/8/8/8/8/7K w - - 0 1"
        text = explain_move(fen, "a7b8q")
        self.assertIn("piyonu b8 karesine oyna ve vezire terfi ettir.", text)
        self.assertIn("Rakibin kalesini alırsın.", text)
        self.assertTrue(text.endswith("Şah çekersin."))

    def test_underpromotions_name_the_selected_piece(self):
        fen = "7k/P7/8/8/8/8/8/7K w - - 0 1"
        for suffix, name in (("n", "ata"), ("b", "file"), ("r", "kaleye"), ("q", "vezire")):
            with self.subTest(promotion=suffix):
                self.assertIn(f"ve {name} terfi ettir.", explain_move(fen, "a7a8" + suffix))

    def test_mate_is_distinguished_from_check(self):
        text = explain_move("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "g6g7")
        self.assertTrue(text.endswith("Rakibi mat edersin."))
        self.assertNotIn("Şah çekersin", text)

    def test_stalemate_is_explained_as_a_draw(self):
        text = explain_move("7k/5K2/8/6Q1/8/8/8/8 w - - 0 1", "g5g6")
        self.assertTrue(text.endswith("Pat olur; oyun berabere biter."))

    def test_invalid_missing_or_wrong_turn_input_cannot_make_up_an_explanation(self):
        for fen, uci in (("", "g5f7"), ("bad", "e2e4"), (chess.STARTING_FEN, "bad"),
                         (chess.STARTING_FEN, "e2e5"), (chess.STARTING_FEN, "e7e5"),
                         (chess.STARTING_FEN, "0000"), (None, None)):
            with self.subTest(fen=fen, move=uci):
                self.assertEqual(explain_move(fen, uci), "")


if __name__ == "__main__":
    unittest.main()
