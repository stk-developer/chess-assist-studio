# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Deterministic tracker regressions; no engine, vision, mouse, or GUI access.

Recovery tests freeze the clock so ordinary results do not depend on machine
load. The timeout regression advances that clock explicitly. ``full_fen`` keeps
even uncapturable en passant targets, unlike python-chess's default FEN output.
"""
from __future__ import annotations

import itertools
import unittest
from unittest.mock import patch

import chess

from .boardutil import (
    placement_diff, placement_from_board, placement_is_plausible,
    placement_to_fen, start_placement,
)
from .tracking import GameTracker, Obs


MIDGAME = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
SPECIAL_STATE = "r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 0 23"


def full_fen(board: chess.Board) -> str:
    return board.fen(en_passant="fen")


def played(fen: str, *moves: str) -> chess.Board:
    board = chess.Board(fen)
    if not board.is_valid():
        raise AssertionError(f"Invalid fixture: {fen}")
    for uci in moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise AssertionError(f"Illegal fixture move {uci}: {full_fen(board)}")
        board.push(move)
    return board


def put(placement, square: str, piece: str | None) -> None:
    index = chess.parse_square(square)
    placement[7 - chess.square_rank(index)][chess.square_file(index)] = piece


def confidence(*low_squares: str, low: float = 0.0):
    result = [[1.0] * 8 for _ in range(8)]
    for square in low_squares:
        index = chess.parse_square(square)
        result[7 - chess.square_rank(index)][chess.square_file(index)] = low
    return result


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.clock = patch("chessbot.tracking.time.monotonic", return_value=0.0)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def tracker_at(self, board: chess.Board, **kwargs) -> GameTracker:
        tracker = GameTracker(**kwargs)
        self.assertTrue(tracker.restore(full_fen(board)))
        return tracker

    def assert_state(self, tracker: GameTracker, expected: chess.Board):
        self.assertIsNotNone(tracker.board)
        self.assertEqual(full_fen(tracker.board), full_fen(expected))

    def assert_path(self, root: chess.Board, observation, expected: chess.Board):
        """Accept equivalent legal paths; never demand a guessed move ordering."""
        replay = root.copy()
        self.assertTrue(observation.moves)
        for move in observation.moves:
            self.assertIn(move, replay.legal_moves)
            replay.push(move)
        self.assertEqual(full_fen(replay), full_fen(expected))
        self.assertEqual(observation.move, observation.moves[-1])
        self.assertEqual(observation.mover, not expected.turn)

    def test_normal_sequence_preserves_full_state_and_observation_metadata(self):
        tracker = GameTracker(our_color=chess.BLACK)
        truth = chess.Board()
        self.assertEqual(tracker.observe(start_placement()).status, Obs.STARTED)
        self.assertFalse(tracker.is_our_turn)
        line = (
            "e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5",
            "e1g1", "g8f6", "f1e1", "e8g8", "d2d4", "e5d4",
            "f3d4", "c6d4", "d1d4", "d7d6",
        )
        for uci in line:
            with self.subTest(move=uci):
                previous = truth.copy()
                truth.push_uci(uci)
                result = tracker.observe(placement_from_board(truth))
                self.assertEqual(result.status, Obs.MOVED)
                self.assertEqual(result.move, chess.Move.from_uci(uci))
                self.assertEqual(len(result.moves), 1)
                self.assert_path(previous, result, truth)
                self.assert_state(tracker, truth)
                self.assertEqual(tracker.turn, truth.turn)
                self.assertEqual(tracker.is_our_turn, truth.turn == chess.BLACK)

    def test_stationary_known_board_preserves_ep_counters_and_rights(self):
        truth = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(truth)
        for _ in range(3):
            self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.UNCHANGED)
            self.assert_state(tracker, truth)

    def test_one_opening_move_bootstraps_with_full_state(self):
        truth = played(chess.STARTING_FEN, "e2e4")
        tracker = GameTracker()
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(result.moves, (chess.Move.from_uci("e2e4"),))
        self.assert_state(tracker, truth)

    def test_two_and_three_skipped_plies_recover_exact_full_state(self):
        cases = (
            ("two single pawn pushes", chess.STARTING_FEN, ("e2e3", "e7e6")),
            ("three pawn capture", chess.STARTING_FEN, ("e2e4", "d7d5", "e4d5")),
            ("two knights", chess.STARTING_FEN, ("g1f3", "b8c6")),
            ("three bishop", full_fen(played(chess.STARTING_FEN, "e2e4", "e7e5")),
             ("f1c4", "g8f6", "c4f7")),
            ("three knight capture", chess.STARTING_FEN, ("g1f3", "e7e5", "f3e5")),
            ("three commuting knights", chess.STARTING_FEN, ("g1f3", "b8c6", "b1c3")),
            ("two castles", "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 7 20",
             ("e1g1", "e8c8")),
            ("three castle rook", "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 7 20",
             ("e1g1", "e8c8", "f1f7")),
            ("two ending in ep", "7k/3p4/8/4P3/8/8/8/7K b - - 12 20",
             ("d7d5", "e5d6")),
            ("three including ep", "7k/3p4/8/4P3/8/8/8/7K b - - 12 20",
             ("d7d5", "e5d6", "h8g8")),
            ("two requiring existing ep", "7k/8/8/3pP3/8/8/8/7K w - d6 0 20",
             ("e5d6", "h8g8")),
            ("three requiring existing ep", "7k/8/8/3pP3/8/8/8/7K w - d6 0 20",
             ("e5d6", "h8g8", "h1g1")),
            ("two promotion", "7k/P7/8/8/8/8/8/7K w - - 4 20",
             ("a7a8q", "h8h7")),
            ("three promotion", "7k/P7/8/8/8/8/8/7K w - - 4 20",
             ("a7a8q", "h8h7", "a8a7")),
        )
        for label, fen, line in cases:
            with self.subTest(case=label):
                root, truth = chess.Board(fen), played(fen, *line)
                tracker = self.tracker_at(root)
                result = tracker.observe(placement_from_board(truth))
                self.assertEqual(result.status, Obs.RECOVERED)
                self.assertEqual(len(result.moves), len(line))
                self.assert_path(root, result, truth)
                self.assert_state(tracker, truth)

    def test_observed_double_push_then_ep_keeps_capture_available(self):
        root = chess.Board("7k/3p4/8/4P3/8/8/8/7K b - - 12 20")
        tracker, truth = self.tracker_at(root), root.copy()
        for uci in ("d7d5", "e5d6"):
            truth.push_uci(uci)
            result = tracker.observe(placement_from_board(truth))
            self.assertEqual(result.status, Obs.MOVED)
            self.assertEqual(result.move.uci(), uci)
            self.assert_state(tracker, truth)

    def test_promotion_piece_is_observed_exactly(self):
        for kind in ("q", "r", "b", "n"):
            with self.subTest(promotion=kind):
                root = chess.Board("7k/P7/8/8/8/8/8/7K w - - 4 20")
                truth = played(full_fen(root), "a7a8" + kind)
                tracker = self.tracker_at(root)
                result = tracker.observe(placement_from_board(truth))
                expected_status = Obs.GAME_OVER if truth.is_game_over() else Obs.MOVED
                self.assertEqual(result.status, expected_status)
                self.assertEqual(result.move, chess.Move.from_uci("a7a8" + kind))
                self.assert_state(tracker, truth)

    def test_transposition_recovers_permissions_with_lowest_feasible_draw_counter(self):
        first = played(chess.STARTING_FEN, "e2e4", "e7e5", "g1f3")
        second = played(chess.STARTING_FEN, "g1f3", "e7e5", "e2e4")
        self.assertEqual(first.board_fen(), second.board_fen())
        self.assertNotEqual(full_fen(first), full_fen(second))
        tracker = self.tracker_at(chess.Board())
        result = tracker.observe(placement_from_board(first))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(tracker.board.fen().split()[:4], first.fen().split()[:4])
        self.assertEqual(tracker.board.halfmove_clock,
                         min(first.halfmove_clock, second.halfmove_clock))
        self.assert_path(chess.Board(), result, second)
        self.assert_state(tracker, second)

    def test_recovery_checks_all_depths_before_deciding_turn(self):
        shorter = played(chess.STARTING_FEN, "e2e4", "e7e5")
        longer = played(chess.STARTING_FEN, "e2e3", "e7e5", "e3e4")
        self.assertEqual(shorter.board_fen(), longer.board_fen())
        self.assertNotEqual(shorter.turn, longer.turn)
        tracker = self.tracker_at(chess.Board())
        result = tracker.observe(placement_from_board(longer))
        self.assertEqual(result.status, Obs.DESYNC,
                         "A unique shortest path does not prove the side to move")
        self.assert_state(tracker, chess.Board())

    def test_opening_bootstrap_does_not_choose_shorter_ambiguous_path(self):
        truth = played(chess.STARTING_FEN, "e2e3", "e7e5", "e3e4")
        tracker = GameTracker()
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.WAITING)
        self.assertIsNone(tracker.board)
        self.assertIsNone(tracker.turn)

    def test_ambiguous_castling_rights_do_not_commit(self):
        fen = "1n2k3/p7/8/8/8/8/8/4K1NR w K - 3 12"
        first = played(fen, "g1f3", "b8c6", "f3g1")
        second = played(fen, "h1h2", "b8c6", "h2h1")
        self.assertEqual(first.board_fen(), second.board_fen())
        self.assertNotEqual(first.castling_rights, second.castling_rights)
        tracker = self.tracker_at(chess.Board(fen))
        self.assertEqual(tracker.observe(placement_from_board(first)).status, Obs.DESYNC)
        self.assert_state(tracker, chess.Board(fen))

    def test_ambiguous_capturable_ep_targets_do_not_commit(self):
        fen = "4k3/4p3/8/8/1p4p1/8/P6P/4K3 w - - 9 12"
        first = played(fen, "a2a4", "e7e5", "h2h4")
        second = played(fen, "h2h4", "e7e5", "a2a4")
        self.assertEqual(first.board_fen(), second.board_fen())
        self.assertTrue(first.has_legal_en_passant())
        self.assertTrue(second.has_legal_en_passant())
        self.assertNotEqual(first.ep_square, second.ep_square)
        tracker = self.tracker_at(chess.Board(fen))
        self.assertEqual(tracker.observe(placement_from_board(first)).status, Obs.DESYNC)
        self.assert_state(tracker, chess.Board(fen))

    def test_uncapturable_ep_transposition_retains_a_feasible_state(self):
        first = played(chess.STARTING_FEN, "a2a4", "e7e5", "h2h4")
        second = played(chess.STARTING_FEN, "h2h4", "e7e5", "a2a4")
        self.assertEqual(first.fen(), second.fen())
        self.assertNotEqual(full_fen(first), full_fen(second))
        tracker = self.tracker_at(chess.Board())
        result = tracker.observe(placement_from_board(second))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(tracker.board.fen().split()[:4], second.fen().split()[:4])
        self.assertIn(full_fen(tracker.board), (full_fen(first), full_fen(second)))
        self.assert_path(chess.Board(), result, tracker.board)

    def test_recovery_respects_configured_depth(self):
        truth = played(chess.STARTING_FEN, "g1f3", "e7e5", "f3e5")
        tracker = self.tracker_at(chess.Board(), recovery_depth=2)
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.DESYNC)
        self.assert_state(tracker, chess.Board())

    def test_expired_recovery_preserves_state_and_can_retry_same_frame(self):
        truth = played(chess.STARTING_FEN, "g1f3", "e7e5", "f3e5")
        target = placement_from_board(truth)
        tracker = self.tracker_at(chess.Board())
        with patch("chessbot.tracking.time.monotonic",
                   side_effect=itertools.count(0.0, 1.0)):
            self.assertEqual(tracker.observe(target).status, Obs.DESYNC)
        self.assert_state(tracker, chess.Board())
        # A fresh tracker proves that this exact target is uniquely recoverable.
        fresh = self.tracker_at(chess.Board())
        self.assertEqual(fresh.observe(target).status, Obs.RECOVERED)
        self.assertEqual(tracker.observe(target).status, Obs.RECOVERED)
        self.assert_state(tracker, truth)

    def test_invalid_piece_counts_and_backrank_pawn_preserve_last_state(self):
        truth = chess.Board(SPECIAL_STATE)
        cases = ("missing king", "extra king", "backrank pawn")
        for label in cases:
            with self.subTest(case=label):
                tracker = self.tracker_at(truth)
                target = placement_from_board(truth)
                if label == "missing king":
                    put(target, "e1", None)
                elif label == "extra king":
                    put(target, "a2", "K")
                else:
                    put(target, "a8", "p")
                self.assertEqual(tracker.observe(target).status, Obs.INVALID)
                self.assert_state(tracker, truth)

    def test_malformed_placements_are_invalid_and_preserve_last_state(self):
        truth = chess.Board(SPECIAL_STATE)
        unknown = placement_from_board(truth)
        put(unknown, "a2", "X")
        short_row = placement_from_board(truth)
        short_row[4] = short_row[4][:-1]
        cases = (
            ("unknown piece", unknown),
            ("missing row", placement_from_board(truth)[:-1]),
            ("short row", short_row),
        )
        for label, target in cases:
            with self.subTest(case=label):
                tracker = self.tracker_at(truth)
                try:
                    result = tracker.observe(target)
                except (IndexError, ValueError, TypeError) as error:
                    self.assert_state(tracker, truth)
                    self.fail(f"Malformed placement escaped validation: {type(error).__name__}: {error}")
                self.assertEqual(result.status, Obs.INVALID)
                self.assert_state(tracker, truth)

    def test_unrelated_low_confidence_noise_tolerates_one_or_two_squares(self):
        truth = played(chess.STARTING_FEN, "e2e4")
        for squares in (("a1",), ("a1", "h8")):
            with self.subTest(noise=squares):
                tracker = self.tracker_at(chess.Board())
                target = placement_from_board(truth)
                for square in squares:
                    put(target, square, None)
                result = tracker.observe(target, confidence(*squares))
                self.assertEqual(result.status, Obs.MOVED)
                self.assertEqual(result.move, chess.Move.from_uci("e2e4"))
                self.assertEqual(result.diff, len(squares))
                self.assert_state(tracker, truth)

    def test_high_confidence_noise_is_rejected_then_clean_frame_recovers(self):
        truth = played(chess.STARTING_FEN, "e2e4")
        tracker = self.tracker_at(chess.Board())
        target = placement_from_board(truth)
        put(target, "a1", None)
        self.assertEqual(tracker.observe(target, confidence()).status, Obs.DESYNC)
        self.assert_state(tracker, chess.Board())
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.MOVED)
        self.assert_state(tracker, truth)

    def test_low_confidence_static_noise_waits_without_advancing(self):
        truth = chess.Board()
        tracker = self.tracker_at(truth)
        target = placement_from_board(truth)
        put(target, "a1", None)
        self.assertEqual(tracker.observe(target, confidence("a1")).status, Obs.WAITING)
        self.assert_state(tracker, truth)

    def test_low_confidence_missing_source_or_destination_never_invents_move(self):
        root = chess.Board("4k3/p7/8/8/8/8/4P3/4K3 w - - 11 23")
        truth = played(full_fen(root), "e2e4")
        for label in ("source not cleared", "destination missing", "destination misread"):
            with self.subTest(case=label):
                tracker = self.tracker_at(root)
                target = placement_from_board(truth)
                if label == "source not cleared":
                    put(target, "e2", "P")
                else:
                    put(target, "e4", None if label == "destination missing" else "N")
                self.assertTrue(placement_is_plausible(target)[0])
                result = tracker.observe(target, confidence("e2", "e4"))
                self.assertIn(result.status, (Obs.WAITING, Obs.DESYNC))
                self.assertFalse(result.moves)
                self.assert_state(tracker, root)

    def test_low_confidence_castling_rook_and_ep_capture_are_decisive(self):
        cases = (
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 7 20", "e1g1", "f1", None),
            (SPECIAL_STATE, "e5d6", "d5", "p"),
        )
        for fen, uci, square, wrong_piece in cases:
            with self.subTest(move=uci):
                root, truth = chess.Board(fen), played(fen, uci)
                tracker = self.tracker_at(root)
                target = placement_from_board(truth)
                put(target, square, wrong_piece)
                result = tracker.observe(target, confidence(square))
                self.assertIn(result.status, (Obs.WAITING, Obs.DESYNC))
                self.assert_state(tracker, root)

    def test_midgame_waits_for_change_then_observed_move_deduces_turn(self):
        root = chess.Board(MIDGAME)
        tracker = GameTracker(our_color=chess.BLACK)
        target = placement_from_board(root)
        for _ in range(3):
            self.assertEqual(tracker.observe(target).status, Obs.WAITING)
            self.assertIsNone(tracker.board)
            self.assertIsNone(tracker.turn)
            self.assertFalse(tracker.is_our_turn)
        truth = played(MIDGAME, "f1c4")
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(result.move, chess.Move.from_uci("f1c4"))
        self.assertEqual(result.mover, chess.WHITE)
        self.assertEqual(placement_from_board(tracker.board), placement_from_board(truth))
        self.assertEqual(tracker.turn, chess.BLACK)
        self.assertTrue(tracker.is_our_turn)
        # The original midgame counters and castling rights are not observable.

    def test_midgame_black_move_also_deduces_turn(self):
        root = played(MIDGAME, "f1c4")
        tracker = GameTracker(our_color=chess.WHITE)
        self.assertEqual(tracker.observe(placement_from_board(root)).status, Obs.WAITING)
        truth = played(full_fen(root), "g8f6")
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(result.move, chess.Move.from_uci("g8f6"))
        self.assertEqual(result.mover, chess.BLACK)
        self.assertEqual(tracker.turn, chess.WHITE)
        self.assertTrue(tracker.is_our_turn)

    def test_midgame_special_move_can_supply_previously_unknown_right(self):
        cases = (
            ("castling", "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 7 20", "e1g1"),
            ("en passant", "7k/8/8/3pP3/8/8/8/7K w - d6 0 20", "e5d6"),
        )
        for label, fen, uci in cases:
            with self.subTest(move=label):
                root, truth = chess.Board(fen), played(fen, uci)
                tracker = GameTracker()
                self.assertEqual(tracker.observe(placement_from_board(root)).status, Obs.WAITING)
                self.assertIsNone(tracker.turn)
                result = tracker.observe(placement_from_board(truth))
                self.assertEqual(result.status, Obs.RECOVERED)
                self.assertEqual(result.move, chess.Move.from_uci(uci))
                self.assertEqual(tracker.turn, chess.BLACK)
                self.assertEqual(placement_from_board(tracker.board), placement_from_board(truth))

    def test_invalid_bootstrap_frame_preserves_original_seed_evidence(self):
        root = chess.Board(MIDGAME)
        tracker = GameTracker()
        self.assertEqual(tracker.observe(placement_from_board(root)).status, Obs.WAITING)
        invalid = placement_from_board(root)
        put(invalid, "e8", None)
        self.assertEqual(tracker.observe(invalid).status, Obs.INVALID)
        truth = played(MIDGAME, "f1c4")
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.RECOVERED)
        self.assertEqual(tracker.turn, chess.BLACK)

    def test_long_gap_reacquisition_keeps_board_until_new_legal_change(self):
        saved = chess.Board()
        tracker = self.tracker_at(saved)
        distant = played(MIDGAME, "f1c4")
        target = placement_from_board(distant)
        # More repeated frames must not turn a stationary unknown position into
        # a guess, even after the reacquisition threshold has been reached.
        for _ in range(6):
            self.assertEqual(tracker.observe(target).status, Obs.DESYNC)
            self.assert_state(tracker, saved)
        truth = played(full_fen(distant), "g8f6")
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.RECOVERED)
        self.assertEqual(result.moves, (chess.Move.from_uci("g8f6"),))
        self.assertEqual(result.mover, chess.BLACK)
        self.assertEqual(tracker.turn, chess.WHITE)
        self.assertEqual(placement_from_board(tracker.board), placement_from_board(truth))
        # Original counters and castling rights are unknown after this long gap.

    def test_reacquisition_checks_all_depths_before_deciding_turn(self):
        fen = "8/8/8/8/2k5/8/4P3/7K w - - 15 50"
        shorter = played(fen, "e2e4", "c4d3")
        longer = played(fen, "e2e3", "c4d3", "e3e4")
        self.assertEqual(shorter.board_fen(), longer.board_fen())
        self.assertNotEqual(shorter.turn, longer.turn)
        saved = chess.Board()
        tracker = self.tracker_at(saved)
        for _ in range(3):
            self.assertEqual(tracker.observe(placement_from_board(chess.Board(fen))).status,
                             Obs.DESYNC)
            self.assert_state(tracker, saved)
        result = tracker.observe(placement_from_board(longer))
        self.assertEqual(result.status, Obs.DESYNC,
                         "Reacquisition must also reject opposite turns at different depths")
        self.assert_state(tracker, saved)

    def test_invalid_reacquisition_frame_preserves_saved_board_and_seed_evidence(self):
        saved, distant = chess.Board(), chess.Board(MIDGAME)
        tracker = self.tracker_at(saved)
        for _ in range(3):
            self.assertEqual(tracker.observe(placement_from_board(distant)).status, Obs.DESYNC)
        invalid = placement_from_board(distant)
        put(invalid, "e8", None)
        self.assertEqual(tracker.observe(invalid).status, Obs.INVALID)
        self.assert_state(tracker, saved)
        truth = played(MIDGAME, "f1c4")
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.RECOVERED)
        self.assertEqual(tracker.turn, chess.BLACK)

    def test_known_legal_history_takes_priority_over_reacquisition_seeds(self):
        saved = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(saved)
        for _ in range(3):
            self.assertEqual(tracker.observe(placement_from_board(chess.Board(MIDGAME))).status,
                             Obs.DESYNC)
            self.assert_state(tracker, saved)
        truth = played(SPECIAL_STATE, "e5d6")
        result = tracker.observe(placement_from_board(truth))
        self.assertEqual(result.status, Obs.MOVED)
        self.assertEqual(result.move, chess.Move.from_uci("e5d6"))
        self.assert_state(tracker, truth)

    def test_check_can_determine_only_legal_midgame_turn(self):
        truth = chess.Board("4k3/4R3/8/8/8/8/8/4K3 b - - 7 19")
        tracker = GameTracker()
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.STARTED)
        self.assertEqual(tracker.turn, chess.BLACK)
        self.assertEqual(placement_from_board(tracker.board), placement_from_board(truth))

    def test_manual_sync_same_turn_preserves_known_rights_ep_counters_and_stack(self):
        truth = played(MIDGAME, "f1c4", "g8f6")
        tracker = GameTracker()
        tracker.board = truth.copy()
        ok, note = tracker.sync_manual(placement_from_board(truth), our_turn=True)
        self.assertTrue(ok, note)
        self.assert_state(tracker, truth)
        self.assertEqual(tracker.board.move_stack, truth.move_stack)
        ep_board = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(ep_board)
        ok, note = tracker.sync_manual(placement_from_board(ep_board), our_turn=True)
        self.assertTrue(ok, note)
        self.assert_state(tracker, ep_board)

    def test_manual_turn_correction_preserves_rights_counters_but_clears_stale_ep(self):
        truth = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(truth)
        ok, note = tracker.sync_manual(placement_from_board(truth), our_turn=False)
        self.assertTrue(ok, note)
        expected = truth.copy()
        expected.turn = chess.BLACK
        expected.ep_square = None
        self.assert_state(tracker, expected)
        self.assertEqual(tracker.board.move_stack, [])

    def test_invalid_manual_turn_preserves_last_verified_board(self):
        truth = chess.Board("4k3/4R3/8/8/8/8/8/4K3 b - - 7 19")
        tracker = self.tracker_at(truth)
        ok, _ = tracker.sync_manual(placement_from_board(truth), our_turn=True)
        self.assertFalse(ok)
        self.assert_state(tracker, truth)

    def test_restore_preserves_full_fen_and_observation_still_must_match(self):
        truth = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(truth)
        self.assert_state(tracker, truth)
        self.assertEqual(tracker.observe(placement_from_board(truth)).status, Obs.UNCHANGED)
        unrelated = played(chess.STARTING_FEN, "e2e4")
        self.assertEqual(tracker.observe(placement_from_board(unrelated)).status, Obs.DESYNC)
        self.assert_state(tracker, truth)
        after = played(SPECIAL_STATE, "e5d6")
        self.assertEqual(tracker.observe(placement_from_board(after)).status, Obs.MOVED)
        self.assert_state(tracker, after)

    def test_invalid_restore_preserves_last_verified_state(self):
        truth = chess.Board(SPECIAL_STATE)
        tracker = self.tracker_at(truth)
        for invalid in ("not a fen", "8/8/8/8/8/8/8/K7 w - - 0 1",
                        "8/8/8/8/8/8/4k3/4K3 w - - 0 1"):
            with self.subTest(fen=invalid):
                self.assertFalse(tracker.restore(invalid))
                self.assert_state(tracker, truth)

    def test_reset_forgets_prior_board_and_bootstrap_seeds(self):
        tracker = GameTracker()
        self.assertEqual(tracker.observe(placement_from_board(chess.Board(MIDGAME))).status, Obs.WAITING)
        tracker.reset()
        self.assertIsNone(tracker.turn)
        self.assertEqual(tracker.observe(start_placement()).status, Obs.STARTED)
        self.assert_state(tracker, chess.Board())
        tracker.reset()
        self.assertIsNone(tracker.board)
        self.assertFalse(tracker.is_our_turn)

    def test_legal_return_to_start_is_not_a_new_game(self):
        truth = chess.Board()
        tracker = self.tracker_at(truth)
        for uci in ("g1f3", "g8f6", "f3g1", "f6g8"):
            truth.push_uci(uci)
            result = tracker.observe(placement_from_board(truth))
            self.assertEqual(result.status, Obs.MOVED, f"Legal return {uci} lost game history")
            self.assert_state(tracker, truth)
        self.assertEqual(tracker.board.move_stack, truth.move_stack)

    def test_start_frame_from_unreachable_midgame_resets_game(self):
        tracker = self.tracker_at(chess.Board(SPECIAL_STATE))
        self.assertEqual(tracker.observe(start_placement()).status, Obs.NEW_GAME)
        self.assert_state(tracker, chess.Board())


class BoardUtilTests(unittest.TestCase):
    def test_placement_roundtrip_maps_corners_and_uses_explicit_turn(self):
        board = chess.Board(SPECIAL_STATE)
        placement = placement_from_board(board)
        self.assertEqual((placement[0][0], placement[0][7], placement[7][0], placement[7][7]),
                         ("r", "r", "R", "R"))
        rebuilt = chess.Board(placement_to_fen(placement, "b"))
        self.assertEqual(placement_from_board(rebuilt), placement)
        self.assertEqual(full_fen(rebuilt), board.board_fen() + " b - - 0 1")

    def test_diff_reports_all_special_move_squares(self):
        for fen, uci, expected in (
            (SPECIAL_STATE, "e5d6", {"e5", "d5", "d6"}),
            (SPECIAL_STATE, "e1g1", {"e1", "f1", "g1", "h1"}),
            ("7k/P7/8/8/8/8/8/7K w - - 4 20", "a7a8q", {"a7", "a8"}),
        ):
            with self.subTest(move=uci):
                before, after = chess.Board(fen), played(fen, uci)
                changed = placement_diff(placement_from_board(before), placement_from_board(after))
                named = {chess.square_name(chess.square(col, 7 - row)) for row, col in changed}
                self.assertEqual(named, expected)


if __name__ == "__main__":
    unittest.main()
