# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Rendered screen -> orientation -> engine -> fake input -> observed legal move."""
from __future__ import annotations

import itertools
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chess

from .bot import BotWorker
from .config import Settings
from .selftest import render_screen
from .vision import create_profile


class RenderedAutoplayTests(unittest.TestCase):
    def exercise(self, bottom):
        with tempfile.TemporaryDirectory() as directory:
            first, corners = render_screen(chess.Board(), seed=13)
            with patch("chessbot.vision.profile_dir", side_effect=lambda name: Path(directory) / name):
                profile, report = create_profile("fixture", first, corners, "white", log=lambda text: None)
            self.assertTrue(report["ok"])
            settings = Settings(profile="fixture", board_color="auto", suggest_only=False,
                                engine_path=__file__, delay_min=0, delay_max=0,
                                humanize_mouse=False, save_debug=False)
            worker = BotWorker(settings)
            worker.log = Mock()
            worker._sleep_stop = lambda seconds: not worker._stop
            board = chess.Board()
            played = []
            statuses, errors = [], []
            worker.sig_status.connect(statuses.append)
            worker.sig_error.connect(errors.append)
            captured = first
            captures = 0
            own_move = "e2e4" if bottom == "white" else "e7e5"
            flip = bottom == "black"
            geometry_points = []

            def fresh_frame():
                # Browsers rotate square positions while keeping sprites upright.
                view = board.transform(chess.flip_vertical).transform(chess.flip_horizontal) if flip else board
                return render_screen(view, seed=13)[0]

            captured = fresh_frame()

            def grab():
                nonlocal captures, captured
                captures += 1
                if bottom == "black" and captures == 7:
                    self.assertFalse(played, "Black must wait for White's opening move")
                    board.push_uci("e2e4")
                    captured = fresh_frame()
                if captures > 22:
                    worker.stop()
                return captured

            def analyse(position, *args):
                self.assertEqual(position.turn, bottom == "white")
                move = chess.Move.from_uci(own_move)
                self.assertIn(move, position.legal_moves)
                return SimpleNamespace(move=move, pv_san=[position.san(move)], score_text="+0.1", info={})

            def play(move, geom, *args):
                nonlocal captured
                self.assertTrue(worker._orientation_ready)
                self.assertFalse(worker._mouse_interrupted())
                self.assertEqual(profile.color_at_bottom, bottom)
                source, target = geom.center(move.from_square), geom.center(move.to_square)
                x1, y1, x2, y2 = profile.bbox
                for x, y in (source, target):
                    self.assertTrue(x1 < x < x2 and y1 < y < y2)
                # Both colors' home pawns move upwards from the bottom of screen.
                self.assertGreater(source[1], target[1])
                geometry_points.append((source, target))
                self.assertIn(move, board.legal_moves)
                played.append(move.uci())
                board.push(move)
                captured = fresh_frame()

            grabber, engine, mouse = Mock(), Mock(), Mock()
            grabber.grab.side_effect = grab
            engine.start.return_value = "Fixture engine"
            engine.analyse.side_effect = analyse
            mouse.play.side_effect = play
            # The fixture grabs the entire rendered screen, whose origin is 0,0.
            # Real capture uses a bounding crop; both paths use the same homography.
            with patch("chessbot.bot.load_profile", return_value=profile), \
                    patch("chessbot.bot.Stockfish", return_value=engine), \
                    patch("chessbot.bot.ScreenGrabber", return_value=grabber), \
                    patch("chessbot.bot.MousePlayer", return_value=mouse), \
                    patch("chessbot.bot.time.sleep"), \
                    patch("chessbot.bot.time.time", side_effect=itertools.count(1, 1)):
                # Adapt only screenshot cropping, preserving actual warp/read code.
                original_warp = profile.warp
                profile.warp = lambda screen, origin=(0, 0): original_warp(screen, (0, 0))
                worker.run()

            self.assertEqual(errors, [])
            self.assertEqual(played, [own_move])
            self.assertEqual(len(geometry_points), 1)
            self.assertEqual(worker.tracker.board.board_fen(), board.board_fen())
            self.assertEqual(worker.tracker.board.turn, board.turn)
            self.assertTrue(any(status["orientation_ready"] and status["board_color"] == bottom
                                for status in statuses))
            mouse.play_clicks.assert_not_called()
            engine.close.assert_called_once()
            grabber.close.assert_called_once()

    def test_white_screen_automatically_plays_and_verifies_the_legal_move(self):
        self.exercise("white")

    def test_black_screen_reuses_white_calibration_waits_and_plays_black(self):
        self.exercise("black")


if __name__ == "__main__":
    unittest.main()
