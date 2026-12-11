# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Verified multilingual move facts; run with python -m unittest chessbot.test_move_i18n."""
from __future__ import annotations

import re
import unittest
from unittest.mock import patch

import chess

from .move_text import explain_move


LANGUAGES = ("en", "tr", "de", "es", "fr", "pt")
PIECE_POSITION = "7k/8/8/8/8/8/8/RNBQK3 w - - 0 1"
PROMOTION_POSITION = "7k/P7/8/8/8/8/8/7K w - - 0 1"
CAPTURE_PROMOTION_POSITION = "1r5k/P7/8/8/8/8/8/7K w - - 0 1"


class MoveExplanationLanguageTests(unittest.TestCase):
    def assert_legal_explanation(self, fen, uci, language, *squares):
        board = chess.Board(fen)
        self.assertTrue(board.is_valid())
        self.assertIn(chess.Move.from_uci(uci), board.legal_moves)
        text = explain_move(fen, uci, language=language)
        self.assertTrue(text)
        self.assertNotIn("{", text)
        self.assertNotIn("}", text)
        self.assertEqual(set(re.findall(r"\b[a-h][1-8]\b", text)),
                         {uci[:2], uci[2:4], *squares})
        self.assertEqual(board.fen(), fen)
        return text

    def test_normal_pawn_move_is_translated_in_all_six_languages(self):
        expected = {
            "en": "Move the pawn from e2 to e4.",
            "tr": "e2 karesindeki piyonu e4 karesine oyna.",
            "de": "Ziehe den Bauern von e2 nach e4.",
            "es": "Mueve el peón de e2 a e4.",
            "fr": "Déplace le pion de e2 à e4.",
            "pt": "Move o peão de e2 para e4.",
        }
        for language, sentence in expected.items():
            with self.subTest(language=language):
                self.assertEqual(self.assert_legal_explanation(chess.STARTING_FEN, "e2e4", language),
                                 sentence)

    def test_all_piece_names_and_original_squares(self):
        cases = (("b1c3", 0), ("c1f4", 1), ("a1a4", 2), ("d1d3", 3), ("e1f2", 4))
        names = {
            "en": ("knight", "bishop", "rook", "queen", "king"),
            "tr": ("atı", "fili", "kaleyi", "veziri", "şahı"),
            "de": ("Springer", "Läufer", "Turm", "Dame", "König"),
            "es": ("caballo", "alfil", "torre", "dama", "rey"),
            "fr": ("cavalier", "fou", "tour", "dame", "roi"),
            "pt": ("cavalo", "bispo", "torre", "rainha", "rei"),
        }
        for language in LANGUAGES:
            for uci, index in cases:
                with self.subTest(language=language, move=uci):
                    text = self.assert_legal_explanation(PIECE_POSITION, uci, language)
                    self.assertIn(names[language][index], text)

    def test_captures_name_the_actual_captured_piece_in_all_languages(self):
        names = {
            "en": ("pawn", "knight", "bishop", "rook", "queen"),
            "tr": ("piyonunu", "atını", "filini", "kalesini", "vezirini"),
            "de": ("Bauern", "Springer", "Läufer", "Turm", "Dame"),
            "es": ("peón", "caballo", "alfil", "torre", "dama"),
            "fr": ("pion", "cavalier", "fou", "tour", "dame"),
            "pt": ("peão", "cavalo", "bispo", "torre", "rainha"),
        }
        for index, kind in enumerate((chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)):
            board = chess.Board(None)
            for square, piece in ((chess.A1, chess.Piece(chess.KING, chess.WHITE)),
                                  (chess.H8, chess.Piece(chess.KING, chess.BLACK)),
                                  (chess.D4, chess.Piece(chess.KNIGHT, chess.WHITE)),
                                  (chess.F5, chess.Piece(kind, chess.BLACK))):
                board.set_piece_at(square, piece)
            for language in LANGUAGES:
                with self.subTest(language=language, captured=kind):
                    text = self.assert_legal_explanation(board.fen(), "d4f5", language)
                    self.assertIn(names[language][index], text.split(". ")[1])

    def test_capture_sentences_preserve_english_and_turkish(self):
        fen = "7k/8/8/4p3/5N2/8/8/K7 b - - 0 1"
        expected = {
            "en": "Move the pawn from e5 to f4. You capture the opponent's knight.",
            "tr": "e5 karesindeki piyonu f4 karesine oyna. Rakibin atını alırsın.",
        }
        for language, sentence in expected.items():
            with self.subTest(language=language):
                self.assertEqual(self.assert_legal_explanation(fen, "e5f4", language), sentence)

    def test_both_colors_of_en_passant_keep_the_actual_captured_square(self):
        for sans, uci, captured in ((["e4", "a6", "e5", "d5"], "e5d6", "d5"),
                                    (["a3", "e5", "d4", "e4", "f4"], "e4f3", "f4")):
            board = chess.Board()
            for san in sans:
                board.push_san(san)
            self.assertTrue(board.is_en_passant(chess.Move.from_uci(uci)))
            for language in LANGUAGES:
                with self.subTest(language=language, move=uci):
                    text = self.assert_legal_explanation(board.fen(), uci, language, captured)
                    if language == "en":
                        self.assertEqual(text, f"Move the pawn from {uci[:2]} to {uci[2:]}. "
                                         f"You capture the pawn on {captured} en passant.")
                    elif language == "tr":
                        self.assertEqual(text, f"{uci[:2]} karesindeki piyonu {uci[2:]} karesine oyna. "
                                         f"Geçerken alma ile {captured} karesindeki piyonu alırsın.")

    def test_castling_both_sides_and_colors_keeps_both_rook_squares(self):
        for turn, rank in (("w", "1"), ("b", "8")):
            fen = f"r3k2r/8/8/8/8/8/8/R3K2R {turn} KQkq - 0 1"
            for target, side, turkish, rook_from, rook_to in (("g", "kingside", "Kısa", "h", "f"),
                                                            ("c", "queenside", "Uzun", "a", "d")):
                uci = f"e{rank}{target}{rank}"
                for language in LANGUAGES:
                    with self.subTest(language=language, move=uci):
                        text = self.assert_legal_explanation(fen, uci, language,
                                                             f"{rook_from}{rank}", f"{rook_to}{rank}")
                        if language == "en":
                            self.assertEqual(text, f"Castle {side}: king e{rank} → {target}{rank}, "
                                             f"rook {rook_from}{rank} → {rook_to}{rank}.")
                        elif language == "tr":
                            self.assertEqual(text, f"{turkish} rok yap: şah e{rank} → {target}{rank}, "
                                             f"kale {rook_from}{rank} → {rook_to}{rank}.")

    def test_all_four_promotions_name_the_selected_piece(self):
        names = {
            "en": ("knight", "bishop", "rook", "queen"),
            "tr": ("ata", "file", "kaleye", "vezire"),
            "de": ("einen Springer", "einen Läufer", "einen Turm", "eine Dame"),
            "es": ("caballo", "alfil", "torre", "dama"),
            "fr": ("cavalier", "fou", "tour", "dame"),
            "pt": ("cavalo", "bispo", "torre", "rainha"),
        }
        for language in LANGUAGES:
            for index, suffix in enumerate(("n", "b", "r", "q")):
                with self.subTest(language=language, promotion=suffix):
                    text = self.assert_legal_explanation(PROMOTION_POSITION, "a7a8" + suffix, language)
                    self.assertIn(names[language][index], text)
                    if language == "en":
                        self.assertTrue(text.startswith("Move the pawn from a7 to a8 and promote it "
                                                        f"to a {names[language][index]}."))
                    elif language == "tr":
                        self.assertTrue(text.startswith("a7 karesindeki piyonu a8 karesine oyna "
                                                        f"ve {names[language][index]} terfi ettir."))

    def test_capture_promotion_and_check_preserve_sentence_order(self):
        expected = {
            "en": "Move the pawn from a7 to b8 and promote it to a queen. "
                  "You capture the opponent's rook. You give check.",
            "tr": "a7 karesindeki piyonu b8 karesine oyna ve vezire terfi ettir. "
                  "Rakibin kalesini alırsın. Şah çekersin.",
        }
        for language, sentence in expected.items():
            with self.subTest(language=language):
                self.assertEqual(self.assert_legal_explanation(CAPTURE_PROMOTION_POSITION, "a7b8q", language),
                                 sentence)

    def test_check_checkmate_and_stalemate_are_distinguished_in_all_languages(self):
        outcomes = {
            "en": ("You give check.", "You checkmate the opponent.",
                   "Stalemate; the game ends in a draw."),
            "tr": ("Şah çekersin.", "Rakibi mat edersin.", "Pat olur; oyun berabere biter."),
            "de": ("Du gibst Schach.", "Du setzt den Gegner schachmatt.", "Patt; die Partie endet remis."),
            "es": ("Das jaque.", "Das jaque mate al rival.", "Ahogado; la partida termina en tablas."),
            "fr": ("Tu fais échec.", "Tu fais échec et mat à l'adversaire.",
                   "Pat ; la partie se termine par une nulle."),
            "pt": ("Dás xeque.", "Dás xeque-mate ao adversário.", "Afogamento; a partida termina empatada."),
        }
        cases = ((CAPTURE_PROMOTION_POSITION, "a7b8q", 0),
                 ("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "g6g7", 1),
                 ("7k/5K2/8/6Q1/8/8/8/8 w - - 0 1", "g5g6", 2))
        for language in LANGUAGES:
            for fen, uci, outcome in cases:
                with self.subTest(language=language, move=uci):
                    text = self.assert_legal_explanation(fen, uci, language)
                    self.assertTrue(text.endswith(outcomes[language][outcome]))
                    for other in set(range(3)) - {outcome}:
                        self.assertNotIn(outcomes[language][other], text)

    def test_default_and_explicit_none_follow_the_current_language(self):
        with patch("chessbot.move_text.get_language", return_value="en") as selected:
            self.assertEqual(explain_move(chess.STARTING_FEN, "e2e4"), "Move the pawn from e2 to e4.")
            selected.assert_called_once_with()
        with patch("chessbot.move_text.get_language", return_value="fr"):
            self.assertEqual(explain_move(chess.STARTING_FEN, "e2e4", language=None),
                             "Déplace le pion de e2 à e4.")

    def test_explicit_language_overrides_the_current_language(self):
        with patch("chessbot.move_text.get_language", return_value="en") as selected:
            self.assertEqual(explain_move(chess.STARTING_FEN, "e2e4", language="tr"),
                             "e2 karesindeki piyonu e4 karesine oyna.")
            selected.assert_not_called()

    def test_recommendation_must_use_its_own_pre_move_position(self):
        board = chess.Board()
        fen = board.fen()
        board.push_uci("e2e4")
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertTrue(explain_move(fen, "e2e4", language=language))
                self.assertEqual(explain_move(board.fen(), "e2e4", language=language), "")

    def test_invalid_positions_moves_and_wrong_turn_return_empty_in_all_languages(self):
        for language in LANGUAGES:
            for fen, uci in (("", "e2e4"), ("bad", "e2e4"),
                             ("8/8/8/8/8/8/8/8 w - - 0 1", "e2e4"),
                             (chess.STARTING_FEN, "bad"), (chess.STARTING_FEN, "e2e5"),
                             (chess.STARTING_FEN, "e7e5"), (chess.STARTING_FEN, "0000"),
                             (None, None)):
                with self.subTest(language=language, fen=fen, move=uci):
                    self.assertEqual(explain_move(fen, uci, language=language), "")


if __name__ == "__main__":
    unittest.main()
