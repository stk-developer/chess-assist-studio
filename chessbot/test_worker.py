# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Worker regressions with synthetic frames and a fake mouse; no desktop access."""
from __future__ import annotations

import itertools
import random
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chess
import numpy as np

from .automation import AutomationAbort, MousePlayer
from .boardutil import placement_from_board
from .bot import BotWorker
from .config import Settings
from .engine import EngineError, Stockfish
from .tracking import GameTracker, Obs, Observation
from .vision import BoardRead, rotate_read


def board_read(board=None):
    board = board if board is not None else chess.Board()
    return BoardRead([], placement_from_board(board), np.ones((8, 8)), True, "")


class WorkerTests(unittest.TestCase):
    def make_worker(self, board_color="white"):
        worker = BotWorker(Settings(profile="fake", engine_path=__file__, board_color=board_color,
                                    suggest_only=True, save_debug=False))
        worker.log = Mock()
        return worker

    def run_observation(self, status, pending=False):
        worker = self.make_worker()
        worker._analysis_position_matches = Mock(return_value=True)
        frame = np.zeros((120, 120, 3), np.uint8)
        profile = Mock(name="profile", color_at_bottom="white", bbox=(0, 0, 120, 120))
        profile.warp.return_value = frame
        profile.read_warped.return_value = board_read()
        tracker = Mock(board=chess.Board())
        tracker.observe.return_value = Observation(status)
        engine = Mock()
        engine.start.return_value = "Fake Stockfish"
        engine.analyse.return_value = SimpleNamespace(
            move=chess.Move.from_uci("e2e4"), pv_san=["e4"], score_text="+0.1")
        grabber = Mock()
        calls = 0

        def grab():
            nonlocal calls
            calls += 1
            if calls == 3:
                worker.stop()
            return frame

        def observe(*args):
            if pending:
                worker._pending = {"move": chess.Move.from_uci("e2e4"),
                                   "fen": tracker.board.fen(), "at": -100,
                                   "retries": 0}
            return Observation(status)

        tracker.observe.side_effect = observe
        grabber.grab.side_effect = grab
        with patch("chessbot.bot.load_profile", return_value=profile), \
             patch("chessbot.bot.Stockfish", return_value=engine), \
             patch("chessbot.bot.GameTracker", return_value=tracker), \
             patch("chessbot.bot.ScreenGrabber", return_value=grabber), \
             patch("chessbot.bot.BoardGeometry"), \
             patch("chessbot.bot.MousePlayer") as mouse, \
             patch("chessbot.bot.time.sleep"), \
             patch("chessbot.bot.time.time", side_effect=itertools.count(1, 1)):
            worker._run_inner()
        return engine, mouse.return_value

    def test_untrusted_observations_cannot_analyse_or_retry(self):
        for status in (Obs.DESYNC, Obs.INVALID, Obs.NEED_SYNC, Obs.WAITING):
            for pending in (False, True):
                with self.subTest(status=status, pending=pending):
                    engine, mouse = self.run_observation(status, pending)
                    engine.analyse.assert_not_called()
                    mouse.play.assert_not_called()
                    mouse.play_clicks.assert_not_called()

    def test_unchanged_observation_still_analyses(self):
        engine, _ = self.run_observation(Obs.UNCHANGED)
        engine.analyse.assert_called_once()

    def test_failed_engine_start_is_cleaned_up(self):
        worker = self.make_worker()
        profile = Mock(color_at_bottom="white")
        engine = Mock()
        engine.start.side_effect = EngineError("configure failed after spawning")
        with patch("chessbot.bot.load_profile", return_value=profile), \
             patch("chessbot.bot.Stockfish", return_value=engine):
            worker.run()
        engine.close.assert_called_once()
        self.assertIsNone(worker._engine)

    def test_manual_sync_clears_pending_and_analysis(self):
        worker = self.make_worker()
        worker._last_read = board_read()
        worker._pending = {"move": chess.Move.from_uci("e2e4")}
        worker._last_analyzed = "old fen"
        worker.request_sync(True)
        tracker = GameTracker()
        worker._handle_commands(Mock(), tracker)
        self.assertIsNone(worker._pending)
        self.assertIsNone(worker._last_analyzed)
        self.assertEqual(tracker.board.fen(), chess.Board().fen())

    def test_stop_blocks_pending_retry(self):
        worker = self.make_worker()
        tracker = GameTracker()
        tracker.board = chess.Board()
        worker._pending = {"move": chess.Move.from_uci("e2e4"),
                           "fen": tracker.board.fen(), "at": -100, "retries": 0}
        worker.stop()
        mouse = Mock()
        worker._check_pending(tracker, mouse, Mock())
        mouse.play_clicks.assert_not_called()

    def test_stop_cancels_an_active_long_engine_search(self):
        worker = self.make_worker()
        engine = Mock()
        worker._engine = engine
        worker.stop()
        self.assertTrue(worker._stop)
        engine.cancel_analysis.assert_called_once()

    def run_readings(self, readings, initial_fen="", automate=False, prechecks=None, capture_errors=0,
                     board_color="white", profile_color="white", on_read=None,
                     preferred_move="", on_play=None):
        worker = self.make_worker(board_color)
        worker._analysis_position_matches = Mock(return_value=True)
        worker.st.suggest_only = not automate
        worker.st.delay_min = worker.st.delay_max = 0.0
        worker._sleep_stop = Mock(side_effect=lambda seconds: not worker._stop)
        worker._initial_fen = initial_fen
        worker._save_debug = Mock()
        frame = np.zeros((120, 120, 3), np.uint8)
        profile = Mock(color_at_bottom=profile_color, bbox=(0, 0, 120, 120))
        profile.detect_orientation.return_value = SimpleNamespace(color=None, confidence=0.0)
        profile.warp.return_value = frame
        values = iter(readings)

        def read_frame(*args):
            try:
                value = next(values)
                if on_read:
                    on_read(worker)
                return value
            except StopIteration:
                worker.stop()
                return readings[-1]

        profile.read_warped.side_effect = read_frame
        profile.read_image.side_effect = prechecks
        engine = Mock()
        engine.start.return_value = "Fake Stockfish"
        engine.analyse.side_effect = lambda board, *args: SimpleNamespace(
            move=chess.Move.from_uci(preferred_move) if preferred_move else next(iter(board.legal_moves)),
            pv_san=[], score_text="0.00")
        statuses = []
        worker.sig_status.connect(statuses.append)
        grabber = Mock()
        grabber.grab.side_effect = itertools.chain(
            [RuntimeError("capture unavailable")] * capture_errors, itertools.repeat(frame))
        with patch("chessbot.bot.load_profile", return_value=profile), \
                patch("chessbot.bot.Stockfish", return_value=engine), \
                patch("chessbot.bot.ScreenGrabber", return_value=grabber), \
                patch("chessbot.bot.BoardGeometry", return_value=Mock(point_to_screen=lambda x, y: (x, y))), \
                patch("chessbot.bot.MousePlayer") as mouse, \
                patch("chessbot.bot.time.sleep"), \
              patch("chessbot.bot.time.time", side_effect=itertools.count(1, 1)):
            if on_play:
                mouse.return_value.play.side_effect = lambda *args: on_play(worker)
            worker._run_inner()
        return worker, engine, mouse.return_value, statuses

    def test_long_invalid_capture_keeps_history_and_recovers_two_skipped_plies(self):
        truth = chess.Board()
        for move in ("e2e3", "e7e6"):
            truth.push_uci(move)
        invalid = board_read()
        invalid.valid, invalid.note = False, "geçici menü"
        worker, engine, mouse, statuses = self.run_readings(
            [board_read()] * 2 + [invalid] * 65 + [board_read(truth)] * 3)
        self.assertEqual(worker.tracker.board.fen(), truth.fen())
        self.assertEqual(len(worker.tracker.board.move_stack), 2)
        recovering = [s for s in statuses if s["state"] == "toparlanıyor"]
        self.assertTrue(recovering)
        self.assertTrue(all(s["fen"] == chess.STARTING_FEN for s in recovering))
        self.assertTrue(all(not s["tracking_ready"] for s in recovering))
        self.assertTrue(any("otomatik eşleştirildi" in s["message"] for s in statuses))
        mouse.play.assert_not_called()

    def test_repeated_desync_preserves_state_until_legal_image_returns(self):
        truth = chess.Board()
        truth.push_uci("e2e4")
        impossible = board_read()
        impossible.chars[6][0] = None  # a vanished pawn, not a legal move
        worker, _, _, statuses = self.run_readings(
            [board_read()] * 2 + [impossible] * 8 + [board_read(truth)] * 3)
        self.assertEqual(worker.tracker.board.fen(), truth.fen())
        self.assertTrue(any(s["state"] == "toparlanıyor" for s in statuses))

    def test_long_gap_rebuilds_turn_from_a_new_observed_move(self):
        truth = chess.Board()
        for move in ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"):
            truth.push_uci(move)
        detached = board_read(truth)
        truth.push_uci("b5a4")
        worker, _, mouse, statuses = self.run_readings(
            [board_read()] * 2 + [detached] * 5 + [board_read(truth)] * 3)
        self.assertEqual(worker.tracker.board.board_fen(), truth.board_fen())
        self.assertEqual(worker.tracker.board.turn, truth.turn)
        self.assertTrue(any("yeniden kuruldu" in s["message"] for s in statuses))
        mouse.play.assert_not_called()

    def test_midgame_start_learns_turn_from_next_move(self):
        board = chess.Board()
        for move in ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5"):
            board.push_uci(move)
        before = board_read(board)
        board.push_uci("a7a6")
        worker, engine, _, statuses = self.run_readings([before] * 3 + [board_read(board)] * 3)
        self.assertEqual(worker.tracker.board.board_fen(), board.board_fen())
        self.assertEqual(worker.tracker.board.turn, chess.WHITE)
        self.assertEqual(engine.analyse.call_count, 1)
        self.assertTrue(any(s["state"] == "sıra aranıyor" for s in statuses))

    def test_precheck_never_tolerates_uncertain_move_endpoints(self):
        worker = self.make_worker()
        worker.st.suggest_only = False
        tracker = GameTracker()
        tracker.board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        for square in (chess.E2, chess.E4, chess.A3):
            with self.subTest(square=chess.square_name(square)):
                reading = board_read()
                row, col = 7 - chess.square_rank(square), chess.square_file(square)
                reading.chars[row][col] = "N"
                reading.conf[row][col] = 0.01
                profile = Mock()
                profile.read_image.return_value = reading
                self.assertEqual(worker._precheck(profile, Mock(), (0, 0), tracker,
                                                 tracker.board.fen(), move), square == chess.A3)

    def test_pending_turn_override_blocks_precheck(self):
        worker = self.make_worker()
        worker.request_sync(False)
        tracker = GameTracker()
        tracker.board = chess.Board()
        profile = Mock()
        self.assertFalse(worker._precheck(profile, Mock(), (0, 0), tracker,
                                         tracker.board.fen(), chess.Move.from_uci("e2e4")))
        profile.read_image.assert_not_called()

    def test_stop_or_turn_override_during_capture_blocks_precheck(self):
        for interrupt in ("stop", "sync"):
            with self.subTest(interrupt=interrupt):
                worker = self.make_worker()
                worker.st.suggest_only = False
                tracker = GameTracker()
                tracker.board = chess.Board()
                profile = Mock()

                def read_image(*args):
                    worker.stop() if interrupt == "stop" else worker.request_sync(False)
                    return board_read()

                profile.read_image.side_effect = read_image
                self.assertFalse(worker._precheck(profile, Mock(), (0, 0), tracker,
                                                 tracker.board.fen(), chess.Move.from_uci("e2e4")))

    def test_repeated_precheck_noise_waits_and_later_plays_verified_move(self):
        invalid = board_read()
        invalid.valid = False
        after = chess.Board()
        after.push(next(iter(after.legal_moves)))
        worker, engine, mouse, statuses = self.run_readings(
            [board_read()] * 10 + [board_read(after)] * 3, automate=True,
            prechecks=[invalid] * 4 + [board_read()])
        self.assertEqual(engine.analyse.call_count, 1)
        mouse.play.assert_called_once()
        recovering = [s for s in statuses if s["state"] == "toparlanıyor"]
        self.assertGreaterEqual(len(recovering), 4)
        self.assertTrue(all(not s["tracking_ready"] for s in recovering))
        self.assertEqual(worker.tracker.board.fen(), after.fen())

    def test_capture_failure_waits_without_losing_restored_position(self):
        worker, engine, mouse, statuses = self.run_readings(
            [board_read()] * 3, initial_fen=chess.STARTING_FEN, capture_errors=2)
        recovering = [s for s in statuses if s["state"] == "toparlanıyor"]
        self.assertEqual(len(recovering), 2)
        self.assertTrue(all(not s["tracking_ready"] for s in recovering))
        self.assertTrue(all(s["fen"] == chess.STARTING_FEN for s in recovering))
        engine.analyse.assert_called_once()
        mouse.play.assert_not_called()

    def test_failed_manual_sync_also_clears_pending(self):
        worker = self.make_worker()
        worker._last_read = board_read()
        worker._pending = {"move": chess.Move.from_uci("e2e4")}
        worker._last_analyzed = "old fen"
        tracker = Mock()
        tracker.sync_manual.return_value = (False, "invalid turn")
        worker.request_sync(False)
        worker._handle_commands(Mock(), tracker)
        self.assertIsNone(worker._pending)
        self.assertIsNone(worker._last_analyzed)

    def test_auto_white_plays_only_after_orientation_and_board_are_verified(self):
        after = chess.Board()
        after.push(next(iter(after.legal_moves)))
        worker, engine, mouse, statuses = self.run_readings(
            [board_read()] * 3 + [board_read(after)] * 3,
            automate=True, board_color="auto", prechecks=[board_read()])
        self.assertTrue(worker._orientation_ready)
        self.assertEqual(worker._our_color, chess.WHITE)
        engine.analyse.assert_called_once()
        mouse.play.assert_called_once()
        self.assertTrue(any(s["orientation_ready"] and s["board_color"] == "white" for s in statuses))

    def test_auto_black_waits_for_white_then_plays_black_from_reused_white_profile(self):
        before = rotate_read(board_read())
        after_white = chess.Board()
        after_white.push_uci("e2e4")
        after_black = after_white.copy()
        after_black.push(next(iter(after_black.legal_moves)))
        # Profile starts white; after detection subsequent reads use black mapping.
        worker, engine, mouse, statuses = self.run_readings(
            [before] * 2 + [board_read()] * 2 + [board_read(after_white)] * 2
            + [board_read(after_black)] * 3,
            automate=True, board_color="auto", prechecks=[board_read(after_white)])
        self.assertEqual(worker._our_color, chess.BLACK)
        self.assertEqual(worker._profile.color_at_bottom, "black")
        self.assertEqual(worker.tracker.board.board_fen(), after_black.board_fen())
        engine.analyse.assert_called_once()
        self.assertEqual(engine.analyse.call_args.args[0].turn, chess.BLACK)
        mouse.play.assert_called_once()
        self.assertTrue(any(s["orientation_ready"] and s["board_color"] == "black" for s in statuses))

    def test_unknown_auto_orientation_never_analyzes_or_clicks(self):
        sparse = chess.Board("7k/8/8/8/8/8/8/K7 w - - 0 1")
        worker, engine, mouse, statuses = self.run_readings(
            [board_read(sparse)] * 6, automate=True, board_color="auto")
        self.assertFalse(worker._orientation_ready)
        engine.analyse.assert_not_called()
        mouse.play.assert_not_called()
        self.assertTrue(any(s["state"] == "renk aranıyor" for s in statuses))

    def test_manual_orientation_can_override_the_calibrated_direction(self):
        worker, engine, mouse, _ = self.run_readings(
            [board_read()] * 3, board_color="white", profile_color="black")
        self.assertEqual(worker._profile.color_at_bottom, "white")
        engine.analyse.assert_called_once()
        mouse.play.assert_not_called()

    def test_auto_view_flip_updates_mouse_geometry_and_preserves_legal_history(self):
        from .automation import BoardGeometry
        worker = self.make_worker("auto")
        worker._orientation_ready = True
        worker._last_seen = "old frame"
        worker._pending = {"move": chess.Move.from_uci("g1f3")}
        tracker = GameTracker()
        tracker.board = chess.Board()
        tracker.board.push_uci("e2e4")
        tracker.board.push_uci("e7e5")
        saved_fen = tracker.board.fen()
        profile = SimpleNamespace(color_at_bottom="white", _M=np.eye(3))
        geometry = BoardGeometry(profile)
        self.assertEqual(geometry.center(chess.E7), (450.0, 150.0))
        flipped = rotate_read(board_read(tracker.board))
        self.assertIsNone(worker._orient_read(profile, np.zeros((1, 1)), flipped, tracker))
        self.assertTrue(worker._mouse_interrupted())
        aligned = worker._orient_read(profile, np.zeros((1, 1)), flipped, tracker)
        self.assertEqual(aligned.chars, placement_from_board(tracker.board))
        self.assertEqual(geometry.center(chess.E7), (350.0, 650.0))
        self.assertEqual(tracker.board.fen(), saved_fen)
        self.assertEqual(len(tracker.board.move_stack), 2)
        self.assertEqual(tracker.our_color, chess.BLACK)
        self.assertIsNone(worker._pending)

    def test_low_confidence_starting_arrangement_does_not_lock_auto_color(self):
        worker = self.make_worker("auto")
        profile = Mock(color_at_bottom="white")
        profile.detect_orientation.return_value = SimpleNamespace(color=None, confidence=0)
        reading = board_read()
        reading.conf[:] = 0
        for _ in range(3):
            self.assertIsNone(worker._orient_read(profile, np.zeros((1, 1)), reading, GameTracker()))
        self.assertFalse(worker._orientation_ready)

    def test_sparse_resumed_game_recovers_two_plies_before_confirming_either_view(self):
        for bottom in ("white", "black"):
            with self.subTest(bottom=bottom):
                worker = self.make_worker("auto")
                original = chess.Board("7k/7p/8/8/8/8/P7/K7 w - - 0 1")
                current = original.copy()
                current.push_uci("a2a3")
                current.push_uci("h7h6")
                tracker = GameTracker()
                self.assertTrue(tracker.restore(original.fen()))
                profile = SimpleNamespace(color_at_bottom="white")
                sample = board_read(current)
                if bottom == "black":
                    sample = rotate_read(sample)
                self.assertIsNone(worker._orient_read(profile, np.zeros((1, 1)), sample, tracker))
                # Probing must not alter restored permissions, counters or history.
                self.assertEqual(tracker.board.fen(), original.fen())
                aligned = worker._orient_read(profile, np.zeros((1, 1)), sample, tracker)
                self.assertTrue(worker._orientation_ready)
                self.assertEqual(profile.color_at_bottom, bottom)
                self.assertEqual(tracker.observe(aligned.chars, aligned.conf).status, Obs.RECOVERED)
                self.assertEqual(tracker.board.fen(), current.fen())
                self.assertEqual(len(tracker.board.move_stack), 2)
                self.assertEqual(tracker.is_our_turn, bottom == "white")

    def test_autoplay_toggle_clears_completed_analysis_without_restarting_worker(self):
        worker = self.make_worker()
        tracker = GameTracker()
        worker._last_analyzed = "already suggested"
        worker.request_autoplay(True)
        worker._handle_commands(Mock(), tracker)
        self.assertFalse(worker.st.suggest_only)
        self.assertIsNone(worker._last_analyzed)
        self.assertFalse(worker._mouse_interrupted())
        worker._pending = {"move": chess.Move.from_uci("e2e4")}
        worker.request_autoplay(False)
        self.assertTrue(worker._mouse_interrupted())
        worker._handle_commands(Mock(), tracker)
        self.assertTrue(worker.st.suggest_only)
        self.assertIsNone(worker._pending)

    def test_live_enable_after_recommendation_plays_without_restart(self):
        reads = 0
        def enable(worker):
            nonlocal reads
            reads += 1
            if reads == 4:
                worker.request_autoplay(True)
        after = chess.Board()
        after.push(next(iter(after.legal_moves)))
        worker, engine, mouse, _ = self.run_readings(
            [board_read()] * 5 + [board_read(after)] * 3,
            on_read=enable, prechecks=[board_read()])
        self.assertFalse(worker.st.suggest_only)
        self.assertEqual(engine.analyse.call_count, 1)
        mouse.play.assert_called_once()

    def test_turn_and_autoplay_changes_interrupt_delay_without_clicking(self):
        worker = self.make_worker()
        worker.st.suggest_only = False
        worker.request_autoplay(False)
        self.assertFalse(worker._sleep_stop(10))
        self.assertFalse(worker._stop)
        worker._handle_commands(Mock(), GameTracker())
        mouse = Mock()
        worker._pending = {"move": chess.Move.from_uci("e2e4"),
                           "fen": chess.STARTING_FEN, "at": -100, "retries": 0}
        tracker = GameTracker()
        tracker.board = chess.Board()
        worker._check_pending(tracker, mouse, Mock())
        self.assertIsNone(worker._pending)
        mouse.play_clicks.assert_not_called()

    def test_fresh_screen_change_after_search_rejects_the_old_recommendation(self):
        worker = self.make_worker()
        tracker = GameTracker()
        tracker.board = chess.Board()
        changed = chess.Board()
        changed.push_uci("e2e4")
        profile = Mock()
        profile.read_image.return_value = board_read(changed)
        self.assertFalse(worker._analysis_position_matches(profile, Mock(), (0, 0), tracker,
                                                          tracker.board.fen()))
        profile.read_image.return_value = board_read()
        self.assertTrue(worker._analysis_position_matches(profile, Mock(), (0, 0), tracker,
                                                         tracker.board.fen()))

    def test_unreadable_sent_move_has_a_bounded_visible_watchdog_without_retry(self):
        worker = self.make_worker()
        worker.st.suggest_only = False
        worker._pending = {"move": chess.Move.from_uci("e2e4"), "at": 0,
                           "fen": chess.STARTING_FEN, "retries": 0}
        statuses = []
        worker.sig_status.connect(statuses.append)
        with patch("chessbot.bot.time.time", return_value=10):
            worker._pending_watchdog()
            worker._pending_watchdog()
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0]["state"], "hamle bekleniyor")
        self.assertTrue(statuses[0]["pending"])
        self.assertEqual(worker._pending["retries"], 0)

    def test_pending_warning_remains_visible_through_continued_invalid_frames(self):
        invalid = board_read()
        invalid.valid, invalid.note = False, "fixture obstruction"
        worker, _, mouse, statuses = self.run_readings(
            [board_read()] * 2 + [invalid] * 25, automate=True, prechecks=[board_read()])
        self.assertTrue(worker._pending["wait_reported"])
        self.assertEqual(statuses[-1]["state"], "hamle bekleniyor")
        mouse.play.assert_called_once()
        mouse.play_clicks.assert_not_called()

    def test_suspended_promotion_resumes_picker_or_accepts_site_autoqueen(self):
        for already_promoted in (False, True):
            with self.subTest(already_promoted=already_promoted):
                board = chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1")
                after = board.copy()
                after.push_uci("a7a8q")
                picker = board_read(board)
                picker.valid = False
                def resume(worker):
                    if worker.st.suggest_only and worker._suspended_promotion:
                        worker.request_autoplay(True)
                with patch("chessbot.bot.find_promotion_piece", return_value=(50, 50, .9)) as matcher:
                    worker, _, mouse, _ = self.run_readings(
                        [board_read(board)] * 2 + [board_read(after) if already_promoted else picker] * 4
                        + [board_read(after)] * 3,
                        initial_fen=board.fen(), automate=True,
                        prechecks=[board_read(board)], preferred_move="a7a8q",
                        on_play=lambda worker: worker.request_autoplay(False), on_read=resume)
                self.assertFalse(worker.st.suggest_only)
                self.assertEqual(worker.tracker.board.fen(), after.fen())
                self.assertIsNone(worker._suspended_promotion)
                self.assertIsNone(worker._pending)
                mouse.play.assert_called_once()
                mouse.play_clicks.assert_not_called()
                self.assertEqual(mouse.click.call_count, 0 if already_promoted else 1)
                self.assertEqual(matcher.call_count, 0 if already_promoted else 1)

    def test_failed_promotion_drag_retries_original_position_before_asking_for_picker(self):
        worker = self.make_worker()
        worker.st.suggest_only = False
        tracker = GameTracker()
        tracker.board = chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1")
        move = chess.Move.from_uci("a7a8q")
        worker._pending = {"move": move, "at": 0, "fen": tracker.board.fen(), "retries": 0}
        mouse = Mock()
        with patch("chessbot.bot.time.time", return_value=3):
            worker._check_pending(tracker, mouse, Mock())
        mouse.play_clicks.assert_called_once()
        self.assertEqual(worker._pending["retries"], 1)

    def test_stop_interrupts_promotion_wait(self):
        worker = self.make_worker()
        grabber, mouse = Mock(), Mock()
        worker.stop()
        worker._try_promotion(Mock(), grabber, (0, 0), Mock(), mouse,
                              chess.Board(), chess.Move.from_uci("a7a8q"), chess.WHITE)
        grabber.grab.assert_not_called()
        mouse.click.assert_not_called()

    def test_stop_during_promotion_matching_blocks_click(self):
        worker = self.make_worker()
        worker.st.suggest_only = False
        board = chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1")
        move = chess.Move.from_uci("a7a8q")
        profile, mouse = Mock(), Mock()
        profile.read_warped.return_value = SimpleNamespace(valid=False)
        profile.square_center.return_value = (50, 50)
        geom = Mock()
        geom.point_to_screen.return_value = (150, 150)

        def match(*args, **kwargs):
            worker.stop()
            return 150, 150, 0.9

        with patch.object(worker, "_sleep_stop", return_value=True), \
             patch("chessbot.bot.find_promotion_piece", side_effect=match):
            worker._try_promotion(profile, Mock(), (0, 0), geom, mouse,
                                  board, move, chess.WHITE)
        mouse.click.assert_not_called()


class PromotionTests(unittest.TestCase):
    CASES = (
        ("8/P6k/8/8/8/8/6K1/8 w - - 0 1", "a7a8q", (50, 50)),
        ("8/6k1/8/8/8/8/p6K/8 b - - 0 1", "a2a1q", (50, 750)),
    )

    def run_promotion(self, board, move, read, target):
        worker = BotWorker(Settings(board_color="white", suggest_only=False))
        worker.log = Mock()
        profile, mouse, geom = Mock(), Mock(), Mock()
        profile.read_warped.return_value = read
        profile.square_center.return_value = target
        geom.point_to_screen.return_value = (target[0] + 100, target[1] + 200)
        with patch.object(worker, "_sleep_stop", return_value=True), \
             patch("chessbot.bot.find_promotion_piece",
                   return_value=(*target, 0.9)) as matcher:
            worker._try_promotion(profile, Mock(), (0, 0), geom, mouse,
                                  board, move, board.turn)
        return mouse, geom, matcher

    def test_destination_square_queen_button_is_clicked(self):
        for fen, uci, target in self.CASES:
            with self.subTest(move=uci):
                board, move = chess.Board(fen), chess.Move.from_uci(uci)
                read = board_read(board)
                # Picker sprites obscure the board and make placement invalid.
                read.valid = False
                read.note = "promotion menu"
                row = 7 - chess.square_rank(move.to_square)
                read.chars[row][0] = "Q" if board.turn else "q"
                read.chars[row + (1 if board.turn else -1)][0] = (
                    "R" if board.turn else "r")
                mouse, geom, matcher = self.run_promotion(board, move, read, target)
                matcher.assert_called_once()
                geom.point_to_screen.assert_called_once_with(*target)
                mouse.click.assert_called_once_with(target[0] + 100, target[1] + 200)

    def test_already_promoted_position_is_not_clicked(self):
        for fen, uci, target in self.CASES:
            with self.subTest(move=uci):
                board, move = chess.Board(fen), chess.Move.from_uci(uci)
                after = board.copy(stack=False)
                after.push(move)
                mouse, _, matcher = self.run_promotion(board, move, board_read(after), target)
                mouse.click.assert_not_called()
                matcher.assert_not_called()

    def test_pawn_still_on_source_is_not_clicked(self):
        for fen, uci, target in self.CASES:
            with self.subTest(move=uci):
                board, move = chess.Board(fen), chess.Move.from_uci(uci)
                mouse, _, matcher = self.run_promotion(board, move, board_read(board), target)
                mouse.click.assert_not_called()
                matcher.assert_not_called()


class MouseTests(unittest.TestCase):
    def setUp(self):
        self.stopped = False
        self.pa = Mock(FAILSAFE=True)
        self.pa.FailSafeException = type("FailSafeException", (Exception,), {})
        with patch.dict(sys.modules, {"pyautogui": self.pa}):
            self.mouse = MousePlayer(stop_requested=lambda: self.stopped)
        self.mouse.rng = random.Random(42)
        self.mouse._sleep = lambda seconds: not self.stopped
        self.geom = Mock()
        self.geom.center.side_effect = [(100, 100), (200, 200)]
        self.move = chess.Move.from_uci("e2e4")

    def test_stop_mid_drag_releases_exactly_once(self):
        def move_to(*args, **kwargs):
            if self.pa.mouseDown.called:
                self.stopped = True
        self.pa.moveTo.side_effect = move_to
        self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseDown.assert_called_once()
        self.pa.mouseUp.assert_called_once()
        self.assertEqual(self.pa.moveTo.call_count, 2)
        self.assertTrue(self.pa.FAILSAFE)

    def test_failsafe_mid_drag_releases_with_failsafe_disabled(self):
        self.pa.moveTo.side_effect = [None, self.pa.FailSafeException("corner")]

        def release():
            self.assertFalse(self.pa.FAILSAFE)
        self.pa.mouseUp.side_effect = release
        with self.assertRaises(AutomationAbort):
            self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseUp.assert_called_once()
        self.assertTrue(self.pa.FAILSAFE)

    def test_other_drag_errors_release(self):
        self.pa.moveTo.side_effect = [None, RuntimeError("driver error")]
        with self.assertRaisesRegex(RuntimeError, "driver error"):
            self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseUp.assert_called_once()
        self.assertTrue(self.pa.FAILSAFE)

    def test_normal_drag_releases_once(self):
        self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseDown.assert_called_once()
        self.pa.mouseUp.assert_called_once()

    def test_stop_after_mouse_down_releases_without_dragging(self):
        self.pa.mouseDown.side_effect = lambda: setattr(self, "stopped", True)
        self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseDown.assert_called_once()
        self.pa.mouseUp.assert_called_once()
        self.assertEqual(self.pa.moveTo.call_count, 1)

    def test_partial_mouse_down_failure_still_releases(self):
        self.pa.mouseDown.side_effect = RuntimeError("partial press")
        with self.assertRaisesRegex(RuntimeError, "partial press"):
            self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.mouseUp.assert_called_once()

    def test_stop_before_drag_has_no_mouse_calls(self):
        self.stopped = True
        self.mouse.play(self.move, self.geom, (0, 0))
        self.pa.moveTo.assert_not_called()
        self.pa.mouseDown.assert_not_called()
        self.pa.mouseUp.assert_not_called()

    def test_stop_between_clicks_blocks_destination(self):
        self.pa.click.side_effect = lambda: setattr(self, "stopped", True)
        self.mouse.play_clicks(self.move, self.geom, (0, 0))
        self.pa.click.assert_called_once()

    def test_stop_while_positioning_blocks_click(self):
        self.pa.moveTo.side_effect = lambda *args, **kwargs: setattr(self, "stopped", True)
        self.mouse.click(100, 100)
        self.pa.click.assert_not_called()


class StrengthTests(unittest.TestCase):
    def test_skill_fallback_increases_with_elo_and_clamps(self):
        stockfish = Stockfish("unused")
        stockfish.engine = Mock()
        stockfish.options = {"Skill Level": SimpleNamespace(min=0, max=20)}
        levels = []
        for elo in (100, 800, 1200, 1800, 2800, 5000):
            stockfish.set_strength("human", elo)
            levels.append(stockfish.engine.configure.call_args.args[0]["Skill Level"])
        self.assertEqual(levels, [0, 4, 7, 12, 20, 20])

    def test_human_elo_and_full_strength_paths_preserved(self):
        stockfish = Stockfish("unused")
        stockfish.engine = Mock()
        stockfish.options = {"UCI_LimitStrength": object(),
                             "UCI_Elo": SimpleNamespace(min=1320, max=3190),
                             "Skill Level": SimpleNamespace(min=0, max=20)}
        stockfish.set_strength("human", 800)
        self.assertEqual(stockfish.engine.configure.call_args.args[0],
                         {"UCI_LimitStrength": False, "Skill Level": 20})
        stockfish.set_strength("human", 1500)
        self.assertEqual(stockfish.engine.configure.call_args.args[0],
                         {"UCI_LimitStrength": True, "UCI_Elo": 1500, "Skill Level": 20})
        stockfish.set_strength("default", 1500)
        self.assertEqual(stockfish.engine.configure.call_args.args[0],
                         {"UCI_LimitStrength": False, "Skill Level": 20})


if __name__ == "__main__":
    unittest.main()
