# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Qt/Windows regressions. Run: python -m chessbot.test_ui (no mouse input)."""
from __future__ import annotations

import ctypes
import sys
import tempfile
import subprocess
import time
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock, patch

import chess
import numpy as np
from PyQt6.QtCore import QPointF, QThread, Qt, QRect
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtTest import QTest

# Construct Qt before importing any application capture/input module, as main.py does.
APP = QApplication.instance() or QApplication([])

from . import config, gui
from .config import MODE_ORDER, MODES, ROOT, Settings
from .boardutil import placement_from_board
from .gui_widgets import ArrowOverlay, physical_to_qt
from .platform_windows import monitor_rects
from .selftest import render_screen
from .vision import Profile, ScreenGrabber, create_profile
from .i18n import LANGUAGES, tr
from .move_text import explain_move


def events_for(milliseconds=80):
    until = time.monotonic() + milliseconds / 1000
    while time.monotonic() < until:
        APP.processEvents()
        time.sleep(0.005)


class UiRegressions(unittest.TestCase):
    def setUp(self):
        (ROOT / "outputs").mkdir(exist_ok=True)
        self.saves = []
        self.patches = [patch.object(gui, "load_settings", return_value=Settings(board_color="white", language="tr")),
                        patch.object(gui, "save_settings", side_effect=self.saves.append),
                        patch.object(gui.MainWindow, "_setup_hotkeys", lambda self: None)]
        for entry in self.patches:
            entry.start()
        self.window = gui.MainWindow()

    def tearDown(self):
        self.window.close()
        events_for()
        for entry in reversed(self.patches):
            entry.stop()

    def test_topmost_layout_and_analysis_preview(self):
        w = self.window
        w.show()
        events_for()
        self.assertTrue(w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.assertTrue(w.pin_check.isChecked())
        if APP.platformName() == "windows":
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            get_style = user32.GetWindowLongPtrW
            get_style.argtypes = [wintypes.HWND, ctypes.c_int]
            get_style.restype = ctypes.c_ssize_t
            self.assertTrue(get_style(int(w.winId()), -20) & 0x8, "WS_EX_TOPMOST missing")
        for tab in range(w.tabs.count()):
            w.tabs.setCurrentIndex(tab)
            events_for(15)
            self.assertTrue(w.btn_stop.isVisible())
            self.assertTrue(w.rect().contains(w.btn_stop.mapTo(w, w.btn_stop.rect().center())))
        w.tabs.setCurrentIndex(0)
        fen = chess.STARTING_FEN
        w._on_status({"fen": fen, "confidence": 0.83})
        w._on_best({"move": "e2e4", "san": "e4", "score": "+0.25",
                    "pv": "e4 e5 Nf3", "fen": fen})
        self.assertEqual(w.conf_label.value(), 83)
        self.assertEqual(w.board_preview.move, chess.Move.from_uci("e2e4"))
        self.assertIn("Nf3", w.pv_label.text())
        artifacts = ROOT / "outputs"
        artifacts.mkdir(exist_ok=True)
        events_for()
        self.assertTrue(w.grab().save(str(artifacts / "gui-preview.png")))
        w._on_best({"move": ""})
        self.assertIsNone(w.board_preview.move)
        self.assertEqual(w.best_label.text(), "—")
        w.pin_check.setChecked(False)
        self.assertFalse(w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        w.pin_check.setChecked(True)

    def test_language_settings_change_live_without_replacing_worker_or_position(self):
        from .runtime_i18n import localize
        w = self.window
        w.show()
        w.motion_check.setChecked(False)
        w.mode_combo.setCurrentIndex(w.mode_combo.findData("max"))
        w._save_settings_from_ui()
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._set_running(True)
        fen = chess.STARTING_FEN
        w._on_status({"fen": fen, "state": "başladı", "turn": "beyaz", "our_turn": True,
                      "orientation_ready": True, "board_color": "white", "tracking_ready": True,
                      "message": "Tahta takip ediliyor."})
        w._on_best({"fen": fen, "move": "e2e4", "san": "e4", "score": "+0.25"})
        w.tabs.setCurrentIndex(5)
        self.assertTrue(w.language_combo.isEnabled())
        for language in LANGUAGES:
            with self.subTest(language=language):
                w.language_combo.setCurrentIndex(w.language_combo.findData(language))
                events_for(25)
                self.assertEqual(w.settings.language, language)
                self.assertEqual(w.tabs.currentIndex(), 5)
                self.assertEqual(w.page_title.text(), tr("Ayarlar"))
                self.assertIs(w.worker, worker)
                self.assertEqual(w.mode_combo.currentData(), "max")
                self.assertEqual(w.fen_edit.text(), fen)
                self.assertEqual(w.best_label.text(), "e4")
                self.assertEqual(w.turn_label.text(), localize("beyaz") + " — " + tr("senin sıran"))
                self.assertEqual(w.state_label.text(), localize("Başladı"))
                expected = explain_move(fen, "e2e4", language=language)
                self.assertEqual(w.analysis_hint.text(), expected)
                self.assertEqual(w.mini_panel.explanation_label.text(), expected)
                self.assertEqual(w.credit_label.text(), "made by stk developer")
        worker.stop.assert_not_called()
        worker.request_autoplay.assert_not_called()
        worker.request_sync.assert_not_called()
        self.assertTrue(self.saves)

    def test_fresh_window_defaults_to_english_and_keeps_all_six_pages(self):
        with patch.object(gui, "load_settings", return_value=Settings(board_color="white")):
            fresh = gui.MainWindow()
        try:
            fresh.show()
            events_for(40)
            self.assertEqual(fresh.language_combo.currentData(), "en")
            self.assertEqual(fresh.settings.language, "en")
            self.assertEqual(fresh.tabs.count(), 6)
            self.assertEqual(fresh.btn_start.text(), "Start")
            self.assertEqual(fresh.nav_buttons[5].text(), "Settings")
            fresh.tabs.setCurrentIndex(5)
            events_for(220)
            self.assertEqual(fresh.page_title.text(), "Settings")
        finally:
            fresh.close()

    def test_all_languages_fit_minimum_studio_and_mini_sizes(self):
        w = self.window
        w.motion_check.setChecked(False)
        w.show()
        for language in LANGUAGES:
            with self.subTest(language=language):
                w.language_combo.setCurrentIndex(w.language_combo.findData(language))
                w.resize(610, 520)
                events_for(30)
                self.assertEqual((w.width(), w.height()), (610, 520))
                for index in range(6):
                    w.tabs.setCurrentIndex(index)
                    events_for(15)
                    for control in (w.btn_start, w.btn_stop, w.credit_label):
                        bounds = QRect(control.mapTo(w, control.rect().topLeft()), control.size())
                        self.assertTrue(w.rect().contains(bounds), (language, index, control.objectName()))
                w._toggle_compact()
                w.resize(300, 200)
                events_for(25)
                self.assertEqual((w.width(), w.height()), (300, 200))
                for control in (w.mini_panel.btn_start, w.mini_panel.btn_stop,
                                w.mini_panel.pin_check, w.mini_panel.autoplay_check,
                                w.mini_panel.credit_label):
                    bounds = QRect(control.mapTo(w, control.rect().topLeft()), control.size())
                    self.assertTrue(w.rect().contains(bounds), (language, control.objectName()))
                w._toggle_compact()

    def test_language_refresh_preserves_a_newer_error_message(self):
        from .runtime_i18n import localize
        w = self.window
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._on_status({"state": "izliyor", "message": "Tahta takip ediliyor.",
                      "orientation_ready": True, "board_color": "white"})
        error = "Motor geçerli hamle döndürmedi."
        w._on_error(error)
        w.language_combo.setCurrentIndex(w.language_combo.findData("en"))
        self.assertEqual(w.state_label.text(), tr("Hata"))
        self.assertEqual(w.message_label.text(), localize(error))
        self.assertEqual(w.mini_panel.message_label.text(), localize(error))
        self.assertEqual(w._terminal_error, localize(error))

    def test_language_refresh_does_not_reapply_worker_protocol_context(self):
        w = self.window
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._on_status({"state": "izliyor", "fen": chess.STARTING_FEN,
                      "board_color": "white", "orientation_ready": True,
                      "tracking_ready": True, "suggest_only": True})
        w.settings.suggest_only = False
        w._sync_autoplay_controls(True)
        resume = w._resume_state
        with patch.object(w, "_apply_worker_context") as context:
            w.language_combo.setCurrentIndex(w.language_combo.findData("en"))
            context.assert_not_called()
        self.assertFalse(w.settings.suggest_only)
        self.assertEqual(w._resume_state, resume)
        worker.request_autoplay.assert_not_called()

    def test_language_refresh_updates_log_and_empty_profile_without_rewriting_identifiers(self):
        from .runtime_i18n import localize
        w = self.window
        w.profile_combo.clear()
        w.profile_combo.addItem(tr("(profil yok)"), "")
        w.engine_label.setText(tr("yok — BAŞLAT otomatik indirir"))
        w.rail_engine_note.setText(tr("Başlatınca indirilir"))
        w._clear_log()
        source = "Motor hazır: D:\\engines\\Stockfish 19.exe"
        w._append_log(source)
        w._append_log("made by stk developer")
        for language in ("en", "de", "tr"):
            w.language_combo.setCurrentIndex(w.language_combo.findData(language))
            self.assertEqual(w.log.toPlainText(), localize(source) + "\nmade by stk developer")
            self.assertEqual(w.profile_combo.currentText(), tr("(profil yok)"))
            self.assertEqual(w.profile_combo.currentData(), "")
            self.assertEqual(w.engine_label.text(), tr("yok — BAŞLAT otomatik indirir"))
            self.assertEqual(w.rail_engine_note.text(), tr("Başlatınca indirilir"))
        w._clear_log()
        w.language_combo.setCurrentIndex(w.language_combo.findData("fr"))
        self.assertEqual(w.log.toPlainText(), "")

    def test_real_entrypoint_has_no_dpi_warning(self):
        source = '''
import main
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
Original = QApplication
class ShortApplication(Original):
    def __init__(self, args):
        super().__init__(args)
        from chessbot import gui
        from chessbot.config import Settings
        gui.load_settings = lambda: Settings(board_color="white")
        gui.save_settings = lambda *_args: None
        gui.MainWindow._setup_hotkeys = lambda self: None
        QTimer.singleShot(900, self.closeAllWindows)
main.QApplication = ShortApplication
raise SystemExit(main.main())
'''
        result = subprocess.run([sys.executable, "-c", source], cwd=ROOT,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("SetProcessDpiAwareness", result.stderr)
        self.assertNotIn("qt.qpa.window", result.stderr)

    def test_turkish_move_explanation_is_shared_and_cleared_with_the_move(self):
        w = self.window
        board = chess.Board()
        for san in ("e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Na5"):
            board.push_san(san)
        w.show()
        w._on_best({"fen": board.fen(), "move": "g5f7", "san": "Nxf7", "score": "+0.2"})
        expected = "g5 karesindeki atı f7 karesine oyna. Rakibin piyonunu alırsın."
        self.assertEqual(w.analysis_hint.text(), expected)
        self.assertEqual(w.mini_panel.explanation_label.text(), expected)
        self.assertEqual(w.best_label.text(), "Nxf7")
        w._toggle_compact()
        events_for()
        self.assertEqual((w.width(), w.height()), (340, 260))
        self.assertTrue(w.mini_panel.explanation_label.isVisible())
        w._on_status({"state": "izliyor", "fen": board.fen(), "message": "Takip sürüyor."})
        self.assertEqual(w.mini_panel.explanation_label.text(), expected)
        w._on_best({"move": ""})
        self.assertNotIn("f7", w.analysis_hint.text())
        self.assertNotIn("f7", w.mini_panel.explanation_label.text())
        self.assertEqual(w.mini_panel.explanation_label.toolTip(), "")

    def test_secondary_monitor_uses_its_own_origin_and_scale(self):
        screen = SimpleNamespace(name=lambda: "secondary", devicePixelRatio=lambda: 1.5,
                                 geometry=lambda: QRect(-1280, 200, 1280, 720))
        with patch("chessbot.gui_widgets.QGuiApplication.screens", return_value=[screen]):
            point = physical_to_qt(-960, 450, {"secondary": (-1920, 300, 0, 1380)})
        self.assertEqual((point.x(), point.y()), (-640, 300))

    def test_responsive_studio_keeps_controls_inside_the_window(self):
        w = self.window
        w.show()
        for width, height in ((1100, 760), (640, 640), (610, 520)):
            w.resize(width, height)
            events_for(70)
            self.assertLessEqual(w.width(), width + 1)
            for index in range(w.tabs.count()):
                w.tabs.setCurrentIndex(index)
                events_for(35)
                for button in (w.btn_start, w.btn_stop):
                    self.assertTrue(button.isVisible())
                    top_left = button.mapTo(w, button.rect().topLeft())
                    bottom_right = button.mapTo(w, button.rect().bottomRight())
                    self.assertTrue(w.rect().contains(top_left), (width, height, index, top_left))
                    self.assertTrue(w.rect().contains(bottom_right), (width, height, index, bottom_right))
                page = w.tabs.currentWidget()
                self.assertLessEqual(page.widget().width(), page.viewport().width(),
                                     f"Page {index} clips horizontally at {width}px")
            if width < 940:
                self.assertFalse(w.brand_name.isVisible())
                self.assertTrue(all(b.isVisible() for b in w.nav_buttons))

    def test_mini_panel_is_small_and_restores_the_current_workspace(self):
        w = self.window
        w.show()
        w.resize(1100, 760)
        w.tabs.setCurrentIndex(2)
        events_for(280)
        original = w.geometry()
        w.compact_button.click()
        events_for()
        self.assertTrue(w._mini_mode)
        self.assertIs(w.workspace.currentWidget(), w.mini_panel)
        self.assertEqual((w.width(), w.height()), (340, 260))
        self.assertFalse(w.studio_root.isVisible())
        for width, height in ((340, 260), (300, 200)):
            w.resize(width, height)
            events_for(40)
            self.assertEqual((w.width(), w.height()), (width, height))
            for button in (w.mini_panel.btn_start, w.mini_panel.btn_stop,
                           w.mini_panel.expand_button, w.mini_panel.pin_check, w.mini_panel.autoplay_check):
                self.assertTrue(button.isVisible())
                self.assertTrue(w.rect().contains(button.mapTo(w, button.rect().topLeft())))
                self.assertTrue(w.rect().contains(button.mapTo(w, button.rect().bottomRight())))
        w.mini_panel.expand_button.click()
        events_for()
        self.assertFalse(w._mini_mode)
        self.assertEqual(w.tabs.currentIndex(), 2)
        self.assertEqual(w.size(), original.size())
        self.assertTrue(w.btn_start.isVisible())

    def test_mini_controls_and_live_updates_share_the_active_session(self):
        w = self.window
        w.show()
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._set_running(True)
        w._toggle_compact()
        w._on_status({"state": "izliyor", "fen": chess.STARTING_FEN, "turn": "beyaz",
                      "our_turn": True, "confidence": 0.91, "tracking_ready": True})
        w._on_best({"move": "e2e4", "san": "e4", "score": "+0.2"})
        self.assertEqual(w.mini_panel.best_label.text(), "e4")
        self.assertEqual(w.mini_panel.score_label.text(), "+0.2")
        self.assertIn("senin sıran", w.mini_panel.turn_label.text())
        self.assertIn("91", w.mini_panel.conf_label.text())
        w.mini_panel.pin_check.setChecked(False)
        self.assertFalse(w.pin_check.isChecked())
        self.assertFalse(w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.assertTrue(w._mini_mode)
        w.mini_panel.btn_stop.click()
        worker.stop.assert_called_once()
        self.assertFalse(w.mini_panel.btn_stop.isEnabled())
        self.assertEqual(w.mini_panel.state_label.text(), "Durduruluyor")
        w._on_worker_finished()
        self.assertTrue(w.mini_panel.btn_start.isEnabled())
        self.assertEqual(w.mini_panel.best_label.text(), "—")
        self.assertEqual(w.mini_panel.state_label.text(), "Durdu")
        w.motion_check.setChecked(False)
        self.assertFalse(w.mini_panel.state_label.motion_enabled)

    def test_restarting_same_profile_uses_only_verified_position(self):
        w = self.window
        w.settings.profile = "synthetic"
        w.show_overlay.setChecked(False)
        w._on_status({"fen": chess.STARTING_FEN, "tracking_ready": True})
        w._on_status({"fen": "", "tracking_ready": False})
        profile = SimpleNamespace(color_at_bottom=w.settings.board_color)
        worker = Mock()
        worker.isRunning.return_value = False
        with patch.object(gui, "load_profile", return_value=profile), \
                patch.object(gui, "BotWorker", return_value=worker) as create:
            w._start_worker()
            self.assertEqual(create.call_args.kwargs["initial_fen"], chess.STARTING_FEN)
            self.assertEqual(create.call_args.kwargs["initial_color"], "white")
            w._on_worker_finished()
            w.settings.profile = "other"
            w._start_worker()
            self.assertEqual(create.call_args.kwargs["initial_fen"], "")
            self.assertEqual(create.call_args.kwargs["initial_color"], "")
            w._on_worker_finished()

    def test_auto_color_is_default_and_persists_manual_overrides(self):
        self.assertEqual(Settings().board_color, "auto")
        self.assertEqual(config.COLORS["auto"], "Otomatik (alttaki taşlar)")
        w = self.window
        self.assertEqual([w.color_combo.itemData(i) for i in range(w.color_combo.count())],
                         ["auto", "white", "black"])
        with tempfile.TemporaryDirectory(prefix="chess-ui-colors-") as folder, \
                patch.object(config, "CONFIG_PATH", Path(folder) / "config.json"), \
                patch.object(gui, "save_settings", side_effect=config.save_settings):
            for selected in ("auto", "white", "black"):
                w.color_combo.setCurrentIndex(w.color_combo.findData(selected))
                w._save_settings_from_ui()
                self.assertEqual(config.load_settings().board_color, selected)
            config.CONFIG_PATH.write_text('{"board_color": "invalid"}', "utf-8")
            self.assertEqual(config.load_settings().board_color, "auto")

    def test_loading_auto_and_suggestion_only_preserves_selected_mode_and_switches(self):
        w = self.window
        w.settings = Settings(board_color="auto", suggest_only=True, mode="max", language="tr")
        w._load_settings_into_ui()
        self.assertEqual(w.mode_combo.currentData(), "max")
        self.assertEqual(w.color_combo.currentData(), "auto")
        self.assertFalse(w._orientation_ready)
        self.assertTrue(w.suggest_only.isChecked())
        self.assertFalse(w.autoplay_check.isChecked())
        self.assertFalse(w.mini_panel.autoplay_check.isChecked())
        self.assertIn("Sadece öneri", w.mode_caption.text())

    def test_detected_orientation_updates_preview_profile_and_clears_stale_arrows(self):
        w = self.window
        w.color_combo.setCurrentIndex(w.color_combo.findData("auto"))
        w.settings.board_color = "auto"
        profile = SimpleNamespace(color_at_bottom="white")
        profile.set_orientation = Mock(side_effect=lambda color: setattr(profile, "color_at_bottom", color))
        w.active_profile = profile
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w.overlay = Mock()
        overlay = w.overlay
        ready = {"board_color": "black", "orientation_ready": True, "suggest_only": False}
        w._on_status(dict(ready, fen=chess.STARTING_FEN, tracking_ready=True, state="analiz"))
        w._on_best(dict(ready, fen=chess.STARTING_FEN, move="e2e4", san="e4"))
        self.assertEqual(w._detected_color, "black")
        self.assertEqual(profile.color_at_bottom, "black")
        profile.set_orientation.assert_called_with("black")
        self.assertEqual(w.board_preview.orientation, chess.BLACK)
        overlay.show_arrow.assert_called_once_with("e2e4", "", "e4")
        self.assertEqual(w._resume_state[2:], ("black", chess.STARTING_FEN))
        overlay.show_arrow.reset_mock()
        unresolved = dict(ready, board_color="white", orientation_ready=False)
        w._on_status(dict(unresolved, fen=chess.STARTING_FEN, tracking_ready=True, state="bekliyor"))
        w._on_best(dict(unresolved, fen=chess.STARTING_FEN, move="e2e4", san="e4"))
        self.assertEqual(w.fen_edit.text(), "")
        self.assertIsNone(w.last_best)
        self.assertIsNone(w.board_preview.move)
        self.assertEqual(w.mini_panel.best_label.text(), "—")
        self.assertEqual(w.state_label.text(), "Yön aranıyor")
        self.assertEqual(w.state_label.tone, "#82918c")
        self.assertEqual(w._detected_color, "black")
        self.assertEqual(profile.color_at_bottom, "black")
        overlay.show_arrow.assert_not_called()
        self.assertFalse(w.btn_sync_me.isEnabled())
        # A queued recommendation from the previous orientation cannot confirm it again.
        w._on_best(dict(ready, fen=chess.STARTING_FEN, move="e2e4", san="e4"))
        self.assertFalse(w._orientation_ready)
        self.assertEqual(w.best_label.text(), "—")
        self.assertEqual(w.state_label.text(), "Yön aranıyor")
        w._on_status(dict(ready, board_color="white", fen=chess.STARTING_FEN, tracking_ready=True))
        self.assertEqual(profile.color_at_bottom, "white")
        self.assertEqual(w.board_preview.orientation, chess.WHITE)
        w._on_best(dict(ready, fen=chess.STARTING_FEN, move="e2e4", san="e4"))
        self.assertEqual(w._detected_color, "white")
        self.assertEqual(w.best_label.text(), "—")

    def test_auto_resume_passes_concrete_color_and_manual_orientation_can_override_profile(self):
        w = self.window
        w.settings.profile = "synthetic"
        w.settings.board_color = "auto"
        w.color_combo.setCurrentIndex(w.color_combo.findData("auto"))
        w.settings.show_overlay = False
        w.show_overlay.setChecked(False)
        w._resume_state = ("synthetic", "auto", "black", chess.STARTING_FEN)
        profile = SimpleNamespace(color_at_bottom="white")
        profile.set_orientation = Mock(side_effect=lambda color: setattr(profile, "color_at_bottom", color))
        worker = Mock()
        worker.isRunning.return_value = False
        with patch.object(gui, "load_profile", return_value=profile), \
                patch.object(gui, "BotWorker", return_value=worker) as create, \
                patch.object(gui.QMessageBox, "warning") as warning:
            w._start_worker()
            self.assertEqual(create.call_args.kwargs,
                             {"initial_fen": chess.STARTING_FEN, "initial_color": "black"})
            self.assertFalse(w._orientation_ready)
            self.assertEqual(w.fen_edit.text(), "")
            w._on_worker_finished()
            w.settings.board_color = "black"
            w.color_combo.setCurrentIndex(w.color_combo.findData("black"))
            w._start_worker()
            warning.assert_not_called()
            self.assertEqual(profile.color_at_bottom, "black")
            self.assertEqual(w.board_preview.orientation, chess.BLACK)
            self.assertEqual(create.call_args.kwargs, {"initial_fen": "", "initial_color": ""})
            w._on_worker_finished()

    def test_positive_autoplay_toggle_is_live_shared_and_does_not_reenable_on_start(self):
        w = self.window
        # A mock session needs a selected mock profile, including on a fresh install.
        w.profile_combo.addItem("synthetic", "synthetic")
        w.profile_combo.setCurrentIndex(w.profile_combo.findData("synthetic"))
        w.suggest_only.setChecked(True)
        self.assertTrue(w.settings.suggest_only)
        self.assertFalse(w.autoplay_check.isChecked())
        self.assertFalse(w.mini_panel.autoplay_check.isChecked())
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._set_running(True)
        self.assertTrue(w.autoplay_check.isEnabled())
        self.assertTrue(w.mini_panel.autoplay_check.isEnabled())
        worker.request_autoplay.assert_not_called()
        ready = {"board_color": "white", "orientation_ready": True, "suggest_only": True}
        w._on_best(dict(ready, fen=chess.STARTING_FEN, move="e2e4", san="e4"))
        w.mini_panel.autoplay_check.click()
        worker.request_autoplay.assert_called_once_with(True)
        self.assertFalse(w.settings.suggest_only)
        self.assertTrue(w.autoplay_check.isChecked())
        self.assertFalse(w.suggest_only.isChecked())
        self.assertIsNone(w.last_best)
        # An old queued packet cannot undo the requested policy or restore its analysis.
        w._on_best(dict(ready, move="e2e4", san="e4"))
        self.assertTrue(w.autoplay_check.isChecked())
        self.assertEqual(w.best_label.text(), "—")
        w._on_status(dict(ready, suggest_only=False, state="bekliyor"))
        self.assertIsNone(w._pending_autoplay)
        w._on_best(dict(ready, move="e2e4", san="e4"))
        self.assertFalse(w.settings.suggest_only)
        self.assertTrue(w.autoplay_check.isChecked())
        self.assertEqual(w.best_label.text(), "—")
        w.autoplay_check.click()
        self.assertEqual(worker.request_autoplay.call_args.args, (False,))
        self.assertTrue(w.settings.suggest_only)
        self.assertFalse(w.mini_panel.autoplay_check.isChecked())
        self.assertIn("Sadece öneri", w.session_label.text())
        self.assertIn("fare kapalı", w.autoplay_hint.text())
        w._on_status(dict(ready, state="öneri"))
        self.assertEqual(w.state_label.text(), "Sadece öneri")
        self.assertEqual(w.mini_panel.state_label.text(), "Sadece öneri")
        w._on_worker_finished()
        self.assertFalse(w.autoplay_check.isChecked())

    def test_autoplay_relocates_obstructing_panel_and_leaves_clear_panel_in_place(self):
        w = self.window
        w.show()
        w.move(150, 150)
        w.active_profile = SimpleNamespace(corners=((100, 100), (700, 100), (700, 700), (100, 700)))
        screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1500, 1000))
        with patch.object(gui, "physical_to_qt", side_effect=lambda x, y: QPointF(x, y)), \
                patch.object(gui.QGuiApplication, "screens", return_value=[screen]):
            self.assertTrue(w.frameGeometry().intersects(w._board_screen_rect()))
            self.assertTrue(w._ensure_panel_clear())
            self.assertTrue(w._mini_mode)
            self.assertEqual((w.width(), w.height()), (340, 260))
            self.assertFalse(w.frameGeometry().intersects(w._board_screen_rect()))
            previous = w.geometry()
            self.assertTrue(w._ensure_panel_clear())
            self.assertEqual(w.geometry(), previous)
            w.suggest_only.setChecked(True)
            w.move(150, 150)
            worker = Mock()
            worker.isRunning.return_value = False
            worker.request_autoplay.side_effect = lambda enabled: self.assertFalse(
                w.frameGeometry().intersects(w._board_screen_rect()))
            w.worker = worker
            w.mini_panel.autoplay_check.click()
            worker.request_autoplay.assert_called_once_with(True)
            self.assertTrue(w._mini_mode)
            self.assertFalse(w.settings.suggest_only)

    def test_no_room_blocks_live_autoplay_request_and_startup_uses_suggestion_only(self):
        w = self.window
        w.show()
        w.move(30, 30)
        w.suggest_only.setChecked(True)
        profile = SimpleNamespace(color_at_bottom="white", corners=((0, 0), (1500, 0),
                                                                    (1500, 1000), (0, 1000)))
        w.active_profile = profile
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1500, 1000))
        with patch.object(gui, "physical_to_qt", side_effect=lambda x, y: QPointF(x, y)), \
                patch.object(gui.QGuiApplication, "screens", return_value=[screen]):
            w.autoplay_check.click()
            self.assertTrue(w.settings.suggest_only)
            self.assertFalse(w.autoplay_check.isChecked())
            self.assertFalse(w.mini_panel.autoplay_check.isChecked())
            worker.request_autoplay.assert_not_called()
            self.assertIn("Panel tahtayı kapatıyor", w.message_label.text())
            w._on_status({"state": "bekliyor", "message": "Öneri bekleniyor.",
                          "board_color": "white", "orientation_ready": True, "suggest_only": True})
            self.assertIn("Panel tahtayı kapatıyor", w.mini_panel.message_label.text())
            w._on_worker_finished()
            w.settings.profile = "synthetic"
            w.settings.show_overlay = False
            w.settings.suggest_only = False
            w._sync_autoplay_controls(True)
            with patch.object(gui, "load_profile", return_value=profile), \
                    patch.object(gui, "BotWorker", return_value=worker) as create:
                w._start_worker()
                self.assertTrue(create.call_args.args[0].suggest_only)
                self.assertFalse(w.autoplay_check.isChecked())
                self.assertIn("Panel tahtayı kapatıyor", w.message_label.text())
                w._on_worker_finished()

    def test_rapid_navigation_reduced_motion_and_live_arrow_sample(self):
        w = self.window
        w.show()
        w.activateWindow()
        events_for()
        for index in (1, 4, 3, 0, 2):
            w.tabs.setCurrentIndex(index)
            events_for(15)
        events_for(300)
        self.assertIsNone(w.tabs._cover)
        self.assertEqual(sum(b.isChecked() for b in w.nav_buttons), 1)
        self.assertTrue(w.nav_buttons[2].isChecked())
        # Live readings must remain safe after a page has been hidden and restored.
        w.tabs.setCurrentIndex(0)
        w.conf_label.setValue(94)
        events_for(250)
        w.tabs.setCurrentIndex(3)
        events_for(30)
        w.tabs.setCurrentIndex(0)
        w.conf_label.setValue(96)
        events_for(250)
        self.assertEqual(w.conf_label.value(), 96)
        self.assertAlmostEqual(w.conf_label._visual, 96.0, places=1)
        w.motion_check.setChecked(False)
        w.tabs.setCurrentIndex(3)
        self.assertIsNone(w.tabs._cover)
        self.assertFalse(w.board_preview._animations_enabled)
        self.assertFalse(w.btn_start.motion_enabled)
        w.arrow_color.setCurrentIndex(1)
        w.arrow_width.setValue(15)
        w.arrow_opacity.setValue(66)
        w.highlight_check.setChecked(False)
        self.assertEqual(w.arrow_sample.color, "#ffc857")
        self.assertEqual((w.arrow_sample.stroke, w.arrow_sample.alpha, w.arrow_sample.highlights),
                         (15, 66, False))
        w._save_settings_from_ui()
        self.assertFalse(w.settings.ui_animations)

    def test_style_tiles_copy_feedback_and_stopped_position(self):
        w = self.window
        w.tabs.setCurrentIndex(2)
        w.mode_tiles["human"].click()
        self.assertEqual(w.mode_combo.currentData(), "human")
        self.assertTrue(w.elo_spin.isEnabled())
        w.mode_combo.setCurrentIndex(w.mode_combo.findData("defensive"))
        self.assertTrue(w.mode_tiles["defensive"].isChecked())
        self.assertFalse(w.mode_tiles["human"].isChecked())
        self.assertFalse(w.elo_spin.isEnabled())
        board = chess.Board()
        board.push_uci("e2e4")
        w._on_status({"fen": board.fen(), "confidence": 0.9})
        w._on_best({"fen": board.fen(), "move": "e7e5", "san": "e5", "score": "0.00"})
        w._on_worker_finished()
        self.assertEqual(w.board_preview.board.fen(), board.fen())
        self.assertIsNone(w.board_preview.move)
        w._copy_fen()
        self.assertEqual(APP.clipboard().text(), board.fen())
        self.assertIn("kopyalandı", w.toast.label.text())

    def test_twelve_modes_select_from_tiles_and_combo_with_mode_specific_controls(self):
        w = self.window
        expected = {"default", "aggressive", "defensive", "trader", "human", "crazy",
                    "trapper", "brilliant", "max", "positional", "endgame", "bullet"}
        self.assertEqual(set(MODE_ORDER), expected)
        self.assertEqual(w.mode_combo.count(), 12)
        self.assertEqual(set(w.mode_tiles), expected)
        for key, title in (("brilliant", "Brilliant"), ("max", "Max"),
                           ("positional", "Pozisyonel"), ("endgame", "Oyun sonu"),
                           ("bullet", "Bullet")):
            with self.subTest(mode=key):
                w.mode_tiles[key].click()
                self.assertEqual(w.mode_combo.currentData(), key)
                self.assertEqual(w.mode_combo.currentText(), title)
                self.assertEqual(w.mode_desc.text(), MODES[key]["desc"])
                self.assertEqual(w.max_time_spin.isEnabled(), key == "max")
                self.assertEqual(w.threads_spin.isEnabled(), key != "max")
                self.assertTrue(w.hash_spin.isEnabled())
                self.assertFalse(w.elo_spin.isEnabled())
        for key in MODE_ORDER:
            with self.subTest(combo=key):
                w.mode_combo.setCurrentIndex(w.mode_combo.findData(key))
                self.assertTrue(w.mode_tiles[key].isChecked())
                self.assertEqual(sum(tile.isChecked() for tile in w.mode_tiles.values()), 1)
                self.assertEqual(w.max_time_spin.isEnabled(), key == "max")
                self.assertEqual(w.elo_spin.isEnabled(), key == "human")
        w.mode_combo.setCurrentIndex(w.mode_combo.findData("max"))
        w._set_running(True)
        self.assertFalse(w.max_time_spin.isEnabled())
        w._set_running(False)
        self.assertTrue(w.max_time_spin.isEnabled())
        self.assertFalse(w.threads_spin.isEnabled())

    def test_human_300_and_max_time_save_to_disk_and_restore_into_controller(self):
        w = self.window
        self.assertEqual((w.elo_spin.minimum(), w.elo_spin.maximum()), (300, 3200))
        self.assertEqual((w.max_time_spin.minimum(), w.max_time_spin.maximum()), (1.0, 60.0))
        self.assertEqual(w.max_time_spin.singleStep(), 1.0)
        self.assertEqual(w.max_time_spin.value(), 8.0)
        self.assertEqual(Settings().max_think_seconds, 8.0)
        w.mode_combo.setCurrentIndex(w.mode_combo.findData("human"))
        w.elo_spin.setValue(300)
        w.max_time_spin.setValue(37.0)
        w.threads_spin.setValue(3)
        w.hash_spin.setValue(1024)
        with tempfile.TemporaryDirectory(prefix="chess-ui-settings-") as folder, \
                patch.object(config, "CONFIG_PATH", Path(folder) / "config.json"), \
                patch.object(gui, "save_settings", side_effect=config.save_settings):
            w._save_settings_from_ui()
            saved = config.load_settings()
            self.assertEqual((saved.mode, saved.human_elo, saved.max_think_seconds),
                             ("human", 300, 37.0))
            w.mode_combo.setCurrentIndex(w.mode_combo.findData("max"))
            w._save_settings_from_ui()
            saved = config.load_settings()
        self.assertEqual((saved.mode, saved.human_elo, saved.max_think_seconds,
                          saved.threads, saved.hash_mb), ("max", 300, 37.0, 3, 1024))
        w.mode_combo.setCurrentIndex(w.mode_combo.findData("default"))
        w.elo_spin.setValue(1500)
        w.max_time_spin.setValue(8.0)
        w.threads_spin.setValue(1)
        w.hash_spin.setValue(512)
        w.settings = saved
        w._load_settings_into_ui()
        self.assertEqual(w.mode_combo.currentData(), "max")
        self.assertTrue(w.mode_tiles["max"].isChecked())
        self.assertEqual(w.elo_spin.value(), 300)
        self.assertEqual(w.max_time_spin.value(), 37.0)
        self.assertTrue(w.max_time_spin.isEnabled())
        self.assertFalse(w.threads_spin.isEnabled())
        self.assertEqual((w.threads_spin.value(), w.hash_spin.value()), (3, 1024))

    def test_cancelled_provisioner_does_not_show_an_error_dialog(self):
        class Cancelable(gui.EngineProvisioner):
            def run(self):
                while not self.isInterruptionRequested():
                    self.msleep(5)

        w = self.window
        with patch.object(gui, "EngineProvisioner", Cancelable), \
                patch.object(gui.QMessageBox, "critical") as error:
            w._start_provisioner(after_start=False)
            self.assertTrue(w.btn_stop.isEnabled())
            w._hotkey_toggle()  # F8 must also cancel preparation before a worker exists.
            self.assertTrue(w.provisioner.wait(1000))
            events_for()
            error.assert_not_called()
            self.assertIsNone(w.provisioner)
            self.assertTrue(w.btn_start.isEnabled())

    def test_stopping_ignores_queued_position_and_move_signals(self):
        w = self.window
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w.overlay = Mock()
        overlay = w.overlay
        w._set_running(True)
        w.stop_bot()
        w._on_status({"state": "analiz", "fen": chess.STARTING_FEN, "confidence": 0.95})
        w._on_best({"move": "e2e4", "san": "e4", "score": "+0.3"})
        self.assertEqual(w.state_label.text(), "Durduruluyor")
        self.assertEqual(w.mini_panel.state_label.text(), "Durduruluyor")
        self.assertEqual(w.mini_panel.best_label.text(), "—")
        overlay.show_arrow.assert_not_called()
        self.assertFalse(w.mini_panel.btn_stop.isEnabled())
        w._on_worker_finished()
        self.assertFalse(w._worker_stopping)

    def test_worker_error_remains_readable_after_cleanup(self):
        w = self.window
        worker = Mock()
        worker.isRunning.return_value = False
        w.worker = worker
        w._on_error("Örnek motor hatası")
        w._on_worker_finished()
        self.assertEqual(w.state_label.text(), "Hata")
        self.assertEqual(w.mini_panel.state_label.text(), "Hata")
        self.assertEqual(w.message_label.text(), "Örnek motor hatası")
        self.assertEqual(w.mini_panel.message_label.text(), "Örnek motor hatası")
        self.assertTrue(w.mini_panel.btn_start.isEnabled())

    def test_pending_move_attention_is_shared_with_mini(self):
        w = self.window
        w._on_status({"state": "hamle bekleniyor", "board_color": "white", "orientation_ready": True,
                      "suggest_only": False, "message": "Hamle doğrulanamadı; tahtayı görünür tut."})
        for badge in (w.state_label, w.mini_panel.state_label):
            self.assertEqual(badge.text(), "Hamle bekleniyor")
            self.assertEqual(badge.tone, gui.GOLD)

    def test_provision_completion_replaces_preparation_message(self):
        w = self.window
        w.message_label.setText("Stockfish denetleniyor…")
        w._mirror_mini_message()
        w._on_engine_ready("synthetic-engine.exe", False)
        self.assertIn("hazır", w.mini_panel.message_label.text())
        with patch.object(gui.QMessageBox, "critical"):
            w._on_engine_fail("İndirme kesildi")
        self.assertIn("İndirme kesildi", w.mini_panel.message_label.text())

    def test_transition_blocks_controls_until_they_are_visible(self):
        w = self.window
        w.show()
        w.activateWindow()
        w.tabs.setCurrentIndex(2)
        events_for(260)
        w.tabs.setCurrentIndex(3)
        self.assertIsNotNone(w.tabs._cover)
        target = w.show_overlay
        original = target.isChecked()
        point = target.mapToGlobal(target.rect().center())
        hit = APP.widgetAt(point)
        self.assertIs(hit, w.tabs._cover)
        QTest.mouseClick(hit, Qt.MouseButton.LeftButton,
                         pos=hit.mapFromGlobal(point))
        self.assertEqual(target.isChecked(), original)
        events_for(270)
        self.assertIsNone(w.tabs._cover)

    def test_toast_dismissal_survives_motion_and_topmost_changes(self):
        w = self.window
        w.show()
        events_for(40)
        w.toast.notify("Örnek bildirim")
        events_for(200)
        w.toast.dismiss()
        events_for(30)
        w.motion_check.setChecked(False)
        self.assertTrue(w.toast.isHidden())
        w.motion_check.setChecked(True)
        w.toast.notify("İkinci bildirim")
        events_for(60)
        w.pin_check.setChecked(False)
        events_for(80)
        self.assertTrue(w.toast.isHidden())
        self.assertFalse(w.toast._timer.isActive())

    def test_provisioner_owned_until_thread_finishes(self):
        class DelayedFinish(gui.EngineProvisioner):
            def run(self):
                self.sig_done.emit("synthetic-engine.exe")
                self.msleep(120)

        w = self.window
        with patch.object(gui, "EngineProvisioner", DelayedFinish), \
                patch.object(w, "_on_engine_ready") as ready:
            w._start_provisioner(after_start=False)
            thread = w.provisioner
            events_for(40)
            self.assertIs(w.provisioner, thread)
            self.assertTrue(thread.isRunning())
            ready.assert_not_called()
            self.assertTrue(thread.wait(1000))
            events_for()
            self.assertIsNone(w.provisioner)
            ready.assert_called_once_with("synthetic-engine.exe", False)

    def test_close_waits_for_worker_without_terminating_thread(self):
        class SlowWorker(QThread):
            def stop(self):
                pass

            def run(self):
                self.msleep(150)

        w = self.window
        thread = SlowWorker()
        w.worker = thread
        w.show()
        thread.start()
        events_for(20)
        w.close()
        self.assertTrue(w.isVisible())
        self.assertTrue(w._closing)
        self.assertTrue(thread.wait(1500))
        events_for(200)
        self.assertFalse(w.isVisible())
        w.worker = None

    def test_absolute_profile_origin_and_overlay_capture(self):
        w = self.window
        w.hide()
        with tempfile.TemporaryDirectory(prefix="chess-ui-") as folder:
            screen, corners = render_screen(chess.Board())
            origin = (-1800, 70)
            absolute = [[x + origin[0], y + origin[1]] for x, y in corners]
            with patch("chessbot.vision.profile_dir", return_value=Path(folder)):
                profile, report = create_profile("test", screen, absolute, "white",
                                                  log=lambda _: None, screen_origin=origin)
            self.assertTrue(report["ok"])
            self.assertEqual(profile.read_image(screen, origin).chars,
                             placement_from_board(chess.Board()))
            self.assertTrue(np.allclose(profile.corners, absolute))
            before_metadata = (Path(folder) / "profile.json").read_bytes()
            wrong_order = [absolute[1], absolute[0], absolute[2], absolute[3]]
            with patch("chessbot.vision.profile_dir", return_value=Path(folder)):
                with self.assertRaises(ValueError):
                    create_profile("test", screen, wrong_order, "white",
                                   log=lambda _: None, screen_origin=origin)
            self.assertEqual((Path(folder) / "profile.json").read_bytes(), before_metadata)

            if APP.platformName() != "windows":
                return
            # A static local white window makes actual mss capture exclusion measurable.
            base = QWidget()
            base.setWindowFlags(Qt.WindowType.FramelessWindowHint |
                                Qt.WindowType.WindowStaysOnTopHint)
            base.setStyleSheet("background:white;")
            base.setGeometry(60, 60, 400, 400)
            base.show()
            base.raise_()
            events_for(120)
            monitor = monitor_rects()[base.screen().name()]
            dpr = base.screen().devicePixelRatio()
            geo = base.screen().geometry()
            x = monitor[0] + (base.x() - geo.x()) * dpr
            y = monitor[1] + (base.y() - geo.y()) * dpr
            side = 400 * dpr
            metadata = dict(profile.data)
            metadata["corners"] = [[x, y], [x + side, y],
                                    [x + side, y + side], [x, y + side]]
            overlay = ArrowOverlay(Profile(metadata, Path(folder)))
            try:
                self.assertTrue(overlay.capture_safe, "Windows refused capture exclusion")
                # Monitor origin conversion is reversible at the actual scale.
                qt = physical_to_qt(x, y)
                self.assertAlmostEqual(qt.x(), 60, delta=1)
                self.assertAlmostEqual(qt.y(), 60, delta=1)
                grabber = ScreenGrabber((int(x + 10), int(y + 10),
                                         int(x + side - 10), int(y + side - 10)))
                try:
                    before = grabber.grab()
                    overlay.set_style("#ffc857", 12, 90, True)
                    overlay.show_arrow("e2e4", "+0.25", "e4")
                    events_for(150)
                    after = grabber.grab()
                    delta = float(np.abs(before.astype(float) - after.astype(float)).mean())
                    self.assertLess(delta, 0.5, f"Overlay leaked into mss capture: delta={delta}")
                    image = overlay.grab()
                    self.assertTrue(image.save(str(ROOT / "outputs" / "overlay-preview.png")))
                    self.assertTrue(QColor(overlay.color).isValid())
                finally:
                    grabber.close()
            finally:
                overlay.close()
                base.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
