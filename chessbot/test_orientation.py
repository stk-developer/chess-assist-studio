# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Orientation regressions using real classification and deterministic images.

No screen capture, mouse, Qt application, engine, or existing profile is used.
Calibration files live in a temporary directory, including rejected captures.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chess
import cv2
import numpy as np

from .boardutil import KEY_TO_CHAR, placement_from_board, placement_is_plausible
from .selftest import _draw_piece, render_flat, render_screen, screenify
from .vision import BoardRead, Profile, _initial_orientation, create_profile, rotate_read


MIDGAME_LINE = (
    "e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "e1g1", "g8f6",
    "f1e1", "e8g8", "d2d4", "e5d4", "f3d4", "c6d4", "d1d4", "d7d6",
)


def played(*moves: str) -> chess.Board:
    board = chess.Board()
    for move in moves:
        board.push_uci(move)
    return board


def board_read(board: chess.Board, confidence: float = 1.0) -> BoardRead:
    chars = placement_from_board(board)
    inverse = {value: key for key, value in KEY_TO_CHAR.items()}
    keys = [[inverse.get(piece, "empty") for piece in row] for row in chars]
    valid, note = placement_is_plausible(chars)
    return BoardRead(keys, chars, np.full((8, 8), confidence, np.float32), valid, note)


def render_upright_screen(board: chess.Board, black_bottom: bool = False, seed: int = 7):
    """Browser-style view flip: square locations rotate, piece sprites stay upright."""
    flat = render_flat(chess.Board(None), seed=seed)
    for square, piece in board.piece_map().items():
        file, rank = chess.square_file(square), chess.square_rank(square)
        row, col = (rank, 7 - file) if black_bottom else (7 - rank, file)
        _draw_piece(flat, col * 100, row * 100, piece.symbol().lower(),
                    piece.color == chess.WHITE, seed * 1000 + row * 8 + col)
    return screenify(flat)


def screen_at_resolution(board: chess.Board, black_bottom: bool, seed: int = 7,
                         larger: bool = False):
    screen, corners = render_upright_screen(board, black_bottom=black_bottom, seed=seed)
    if larger:
        screen = cv2.resize(screen, (1400, 1080), interpolation=cv2.INTER_LINEAR)
        corners = (np.asarray(corners) * [1.4, 1.2]).tolist()
    return screen, corners


class OrientationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="chess-orientation-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        profile_paths = patch("chessbot.vision.profile_dir", side_effect=lambda name: cls.root / name)
        profile_paths.start()
        cls.addClassCleanup(profile_paths.stop)
        cls.profiles = {}
        cls.reports = {}
        for color in ("white", "black"):
            screen, corners = screen_at_resolution(chess.Board(), color == "black",
                                                    larger=color == "black")
            profile, report = create_profile(color, screen, corners, "auto", log=lambda _: None)
            cls.profiles[color] = profile
            cls.reports[color] = report

    def setUp(self):
        for color, profile in self.profiles.items():
            profile.set_orientation(color)

    def capture(self, profile: Profile, board: chess.Board, bottom: str, seed: int = 12):
        screen, _ = screen_at_resolution(board, bottom == "black", seed,
                                         larger=profile.name == "black")
        warped = profile.warp(screen)
        return warped, profile.read_warped(warped)

    def assert_abstains(self, profile: Profile, read: BoardRead):
        """Repeated ambiguous frames never become a confident orientation guess."""
        original = profile.color_at_bottom
        with patch.object(profile.classifier, "classify", side_effect=AssertionError("read must be reused")):
            results = [profile.detect_orientation(np.zeros((1, 1, 3), np.uint8), read=read)
                       for _ in range(3)]
        for result in results:
            self.assertIsNone(result.color, result)
            self.assertEqual(result.confidence, 0.0)
            self.assertTrue(result.reason)
        self.assertEqual(profile.color_at_bottom, original)
        self.assertEqual(results[0], results[-1])

    def test_auto_calibration_labels_both_colours_before_template_capture(self):
        for color, profile in self.profiles.items():
            with self.subTest(color=color):
                self.assertTrue(self.reports[color]["ok"], self.reports[color])
                self.assertEqual(profile.color_at_bottom, color)
                saved = json.loads((profile.root / "profile.json").read_text("utf-8"))
                self.assertEqual(saved["color_at_bottom"], color)
                bottom_keys = {entry["key"] for entry in saved["templates"] if entry["screen_row"] == 7}
                self.assertTrue(all(key.startswith(color[0]) for key in bottom_keys))
                warped, read = self.capture(profile, chess.Board(), color)
                self.assertEqual(read.chars, placement_from_board(chess.Board()))
                result = profile.detect_orientation(warped, read)
                self.assertEqual(result.color, color)
                self.assertGreaterEqual(result.confidence, 0.95)

    def test_initial_inference_also_supports_flat_screens_and_whole_image_rotation(self):
        flat = render_flat(chess.Board())
        for image, expected in ((flat, "white"), (cv2.rotate(flat, cv2.ROTATE_180), "black")):
            with self.subTest(color=expected):
                result = _initial_orientation(image)
                self.assertEqual(result.color, expected, result)
                self.assertGreaterEqual(result.confidence, 0.90)

    def test_explicit_calibration_still_reads_start_for_both_colours(self):
        for color in ("white", "black"):
            with self.subTest(color=color):
                screen, corners = render_screen(chess.Board(), flip180=color == "black")
                profile, report = create_profile("explicit_" + color, screen, corners, color,
                                                  log=lambda _: None)
                self.assertTrue(report["ok"], report)
                self.assertEqual(profile.color_at_bottom, color)
                self.assertEqual(profile.read_image(screen).chars, placement_from_board(chess.Board()))

    def test_runtime_setter_changes_coordinates_without_modifying_calibration(self):
        profile = self.profiles["white"]
        saved = (profile.root / "profile.json").read_bytes()
        original_data = json.dumps(profile.data, sort_keys=True)
        self.assertEqual(profile.square_center(chess.A1), (50, 750))
        profile.set_orientation("black")
        self.assertEqual(profile.square_center(chess.A1), (750, 50))
        self.assertEqual(profile.color_at_bottom, "black")
        self.assertEqual((profile.root / "profile.json").read_bytes(), saved)
        self.assertEqual(json.dumps(profile.data, sort_keys=True), original_data)
        for invalid in ("auto", "", "WHITE", None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                profile.set_orientation(invalid)
            self.assertEqual(profile.color_at_bottom, "black")

    def test_legacy_auto_field_never_leaves_runtime_orientation_unresolved(self):
        profile = self.profiles["white"]
        legacy = Profile(dict(profile.data, color_at_bottom="auto"), profile.root)
        self.assertIn(legacy.color_at_bottom, ("white", "black"))

    def test_opposite_calibration_resolves_flipped_views_at_both_resolutions(self):
        for calibrated, profile in self.profiles.items():
            for physical in ("white", "black"):
                for seed in (12, 19):
                    with self.subTest(calibrated=calibrated, physical=physical, seed=seed):
                        warped, read = self.capture(profile, chess.Board(), physical, seed)
                        result = profile.detect_orientation(warped, read)
                        self.assertEqual(result.color, physical, (result, read.note))
                        self.assertGreaterEqual(result.confidence, 0.95)
                        self.assertEqual(profile.color_at_bottom, calibrated)
                        corrected = rotate_read(read) if physical != calibrated else read
                        self.assertEqual(corrected.chars, placement_from_board(chess.Board()))

    def test_supplied_read_avoids_another_64_classifications(self):
        profile = self.profiles["white"]
        screen, _ = render_upright_screen(chess.Board(), black_bottom=True, seed=15)
        warped = profile.warp(screen)
        with patch.object(profile.classifier, "classify", wraps=profile.classifier.classify) as classify:
            result = profile.detect_orientation(warped)
            self.assertEqual(result.color, "black")
            self.assertEqual(classify.call_count, 64)
        read = profile.read_warped(warped)
        with patch.object(profile.classifier, "classify", side_effect=AssertionError("duplicate classification")):
            result = profile.detect_orientation(warped, read=read)
        self.assertEqual(result.color, "black")

    def test_mapping_uses_current_runtime_orientation_instead_of_saved_orientation(self):
        profile = self.profiles["white"]
        profile.set_orientation("black")
        warped, read = self.capture(profile, chess.Board(), "white")
        self.assertEqual(profile.detect_orientation(warped, read).color, "white")
        corrected = rotate_read(read)
        profile.set_orientation("white")
        self.assertEqual(corrected.chars, placement_from_board(chess.Board()))
        self.assertEqual(profile.detect_orientation(warped, corrected).color, "white")

    def test_view_flip_with_upright_sprites_uses_the_same_calibration(self):
        truth = played("e2e4", "c7c5")
        screen, _ = render_upright_screen(truth, black_bottom=True, seed=27)
        profile = self.profiles["white"]
        warped = profile.warp(screen)
        read = profile.read_warped(warped)
        result = profile.detect_orientation(warped, read)
        self.assertEqual(result.color, "black", result)
        self.assertEqual(rotate_read(read).chars, placement_from_board(truth))

    def test_legal_openings_and_moves_preserve_piece_colours_during_remap(self):
        for line in (("e2e4",), ("g1f3", "b8c6"), ("e2e4", "d7d5", "e4d5")):
            truth = played(*line)
            for physical in ("white", "black"):
                with self.subTest(line=line, physical=physical):
                    profile = self.profiles["white" if physical == "black" else "black"]
                    warped, read = self.capture(profile, truth, physical, seed=23)
                    result = profile.detect_orientation(warped, read)
                    self.assertEqual(result.color, physical, result)
                    self.assertGreaterEqual(result.confidence, 0.80)
                    if len(line) <= 2:
                        self.assertIn("legal opening", result.reason)
                        self.assertGreaterEqual(result.confidence, 0.92)
                    self.assertEqual(rotate_read(read).chars, placement_from_board(truth))

    def test_dense_midgame_requires_piece_pawn_and_king_support(self):
        truth = played(*MIDGAME_LINE)
        for physical in ("white", "black"):
            with self.subTest(physical=physical):
                profile = self.profiles["white"]
                warped, read = self.capture(profile, truth, physical, seed=24)
                result = profile.detect_orientation(warped, read)
                self.assertEqual(result.color, physical, result)
                self.assertIn("dense position", result.reason)
                self.assertGreaterEqual(result.confidence, 0.80)
                self.assertLess(result.confidence, 0.90)

    def test_bottom_intruder_does_not_choose_its_piece_colour(self):
        truth = chess.Board("1nbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/rNBQKBNR w - - 0 12")
        self.assertTrue(truth.is_valid())
        profile = self.profiles["white"]
        warped, read = self.capture(profile, truth, "white", seed=21)
        self.assertEqual(read.chars[7][0], "r")
        result = profile.detect_orientation(warped, read)
        self.assertEqual(result.color, "white", result)

    def test_sparse_endgame_and_promoted_intruder_abstain(self):
        profile = self.profiles["white"]
        for fen in ("7k/8/8/8/8/8/8/K7 w - - 0 50",
                    "7k/8/8/8/8/8/6K1/q7 w - - 0 50",
                    "7k/P7/8/8/8/8/6K1/8 w - - 0 50"):
            with self.subTest(fen=fen):
                warped, read = self.capture(profile, chess.Board(fen), "white", seed=31)
                self.assertTrue(read.valid, read.note)
                self.assert_abstains(profile, read)

    def test_central_kings_and_insufficient_pawns_do_not_infer_from_piece_majority(self):
        profile = self.profiles["white"]
        central = chess.Board("rnbq1bnr/pppppppp/4k3/8/3K4/8/PPPPPPPP/RNBQ1BNR w - - 0 15")
        pawnless = chess.Board()
        for square in tuple(chess.SQUARES):
            piece = pawnless.piece_at(square)
            if piece is not None and piece.piece_type == chess.PAWN and chess.square_file(square) > 1:
                pawnless.remove_piece_at(square)
        for board in (central, pawnless):
            with self.subTest(fen=board.board_fen()):
                self.assertTrue(board.is_valid())
                self.assert_abstains(profile, board_read(board))

    def test_bad_read_and_low_confidence_abstain_even_for_exact_start(self):
        profile = self.profiles["white"]
        for failure in ("all low", "king low", "invalid flag", "missing king", "unknown piece",
                        "nan", "shape", "above one"):
            with self.subTest(failure=failure):
                read = board_read(chess.Board())
                if failure == "all low":
                    read.conf[:] = 0.01
                elif failure == "king low":
                    read.conf[7, 4] = 0.01
                elif failure == "invalid flag":
                    read.valid = False
                elif failure == "missing king":
                    read.chars[7][4] = None
                elif failure == "unknown piece":
                    read.chars[7][4] = "?"
                elif failure == "nan":
                    read.conf[0, 0] = np.nan
                elif failure == "shape":
                    read.conf = np.ones((7, 8))
                elif failure == "above one":
                    read.conf[0, 0] = 1.5
                self.assert_abstains(profile, read)

    def test_auto_rejects_nonstart_and_ambiguous_screens_before_writing(self):
        same_colour = render_flat(chess.Board(None))
        for square, piece in chess.Board().piece_map().items():
            _draw_piece(same_colour, chess.square_file(square) * 100,
                        (7 - chess.square_rank(square)) * 100,
                        piece.symbol().lower(), True, 100 + square)
        bad_screens = [
            render_screen(played("e2e4")),
            render_screen(played(*MIDGAME_LINE)),
            render_screen(chess.Board("7k/8/8/8/8/8/8/K7 w - - 0 50")),
            screenify(same_colour),
        ]
        for index, (screen, corners) in enumerate(bad_screens):
            with self.subTest(index=index):
                name = f"rejected_{index}"
                with self.assertRaisesRegex(ValueError, "başlangıç"):
                    create_profile(name, screen, corners, "auto", log=lambda _: None)
                self.assertFalse((self.root / name).exists())

    def test_rejected_auto_recalibration_preserves_existing_profile(self):
        profile = self.profiles["white"]
        before = {p.relative_to(profile.root): p.read_bytes()
                  for p in profile.root.rglob("*") if p.is_file()}
        screen, corners = render_screen(played("e2e4"))
        with self.assertRaises(ValueError):
            create_profile("white", screen, corners, "auto", log=lambda _: None)
        after = {p.relative_to(profile.root): p.read_bytes()
                 for p in profile.root.rglob("*") if p.is_file()}
        self.assertEqual(after, before)


class RotateReadTests(unittest.TestCase):
    def test_empty_optional_keys_are_preserved_for_worker_reads(self):
        read = board_read(chess.Board())
        read.keys = []
        result = rotate_read(read)
        self.assertEqual(result.keys, [])
        self.assertEqual(rotate_read(result).chars, read.chars)
        self.assertTrue(result.valid)

    def test_rotation_preserves_piece_identity_and_confidence_without_aliasing(self):
        original = board_read(played("e2e4"))
        original.conf = np.arange(64, dtype=np.float32).reshape(8, 8) / 64
        result = rotate_read(original)
        self.assertEqual(result.chars[3][3], "P")  # e4 -> physical d5
        self.assertEqual(result.keys[3][3], "wp")
        self.assertEqual(float(result.conf[3, 3]), float(original.conf[4, 4]))
        self.assertTrue(result.valid)
        restored = rotate_read(result)
        self.assertEqual(restored.chars, original.chars)
        self.assertEqual(restored.keys, original.keys)
        np.testing.assert_array_equal(restored.conf, original.conf)
        result.chars[3][3] = None
        result.keys[3][3] = "empty"
        result.conf[3, 3] = 0
        self.assertEqual(original.chars[4][4], "P")
        self.assertEqual(original.keys[4][4], "wp")
        self.assertNotEqual(float(original.conf[4, 4]), 0)

    def test_rotation_recalculates_plausibility_and_note(self):
        read = board_read(chess.Board())
        read.valid, read.note = False, "old diagnostic"
        result = rotate_read(read)
        self.assertTrue(result.valid)
        self.assertEqual(result.note, "")
        read.chars[7][4] = None
        read.valid = True
        result = rotate_read(read)
        self.assertFalse(result.valid)
        self.assertTrue(result.note)


if __name__ == "__main__":
    unittest.main()
