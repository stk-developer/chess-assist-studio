# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Isolated view tests: python -m chessbot.test_mini (uses Qt offscreen)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

from PyQt6.QtCore import QPoint, QSize, Qt, QVariantAnimation
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QStackedWidget, QWidget

from .design import ACCENT, GOLD, STYLESHEET
from .mini import MiniPanel
from .i18n import get_language, set_language


class MiniPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance()
        if cls.app is None:
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            cls.app = QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("Run python -m chessbot.test_mini in its own offscreen process")
        # Qt's Windows offscreen plugin starts with an empty font database.
        cls.font_ids = []
        if sys.platform == "win32":
            fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            for filename in ("segoeui.ttf", "seguisb.ttf", "segoeuib.ttf"):
                font_id = QFontDatabase.addApplicationFont(str(fonts / filename))
                if font_id < 0:
                    raise RuntimeError(f"Unable to load Windows font: {filename}")
                cls.font_ids.append(font_id)
        cls.original_font = cls.app.font()
        font = QFont("Segoe UI" if sys.platform == "win32" else "Sans Serif")
        font.setPixelSize(12)
        cls.app.setFont(font)

    @classmethod
    def tearDownClass(cls):
        cls.app.setFont(cls.original_font)
        for font_id in cls.font_ids:
            QFontDatabase.removeApplicationFont(font_id)

    def setUp(self):
        previous_language = get_language()
        set_language("tr")
        self.addCleanup(set_language, previous_language)
        # Exercise the panel as page 1 beneath the same application stylesheet.
        self.window = QMainWindow()
        self.window.setStyleSheet(STYLESHEET)
        self.stack = QStackedWidget()
        self.window.setCentralWidget(self.stack)
        self.stack.addWidget(QWidget())
        self.panel = MiniPanel(self.window)
        self.stack.addWidget(self.panel)
        self.stack.setCurrentWidget(self.panel)
        self.panel.set_animations_enabled(False)
        self.window.resize(320, 250)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def assert_inside(self, widget):
        top_left = widget.mapTo(self.panel, QPoint(0, 0))
        bottom_right = widget.mapTo(self.panel, widget.rect().bottomRight())
        self.assertTrue(widget.isVisible(), widget.objectName() or type(widget).__name__)
        self.assertTrue(self.panel.rect().contains(top_left), (widget, top_left))
        self.assertTrue(self.panel.rect().contains(bottom_right), (widget, bottom_right))

    def test_default_dimensions_and_visible_fit(self):
        standalone = MiniPanel()
        self.addCleanup(standalone.deleteLater)
        self.assertEqual(standalone.size(), QSize(340, 260))
        self.assertEqual(standalone.minimumSize(), QSize(300, 200))
        self.assertEqual(self.stack.indexOf(self.panel), 1)
        self.panel.set_status({
            "state": "senkron", "turn": "beyaz", "our_turn": True, "confidence": 0.83,
            "message": "Tahta değişti; yeni konum otomatik olarak eşitleniyor. Biraz bekle.",
        })
        self.panel.set_best({"move": "a7b8q", "san": "axb8=Q+", "score": "+12.34"})
        for width, height in ((340, 260), (320, 250), (300, 200)):
            with self.subTest(size=(width, height)):
                self.window.resize(width, height)
                self.app.processEvents()
                self.assertEqual(self.window.size(), QSize(width, height))
                self.assertEqual(self.panel.size(), QSize(width, height))
                for widget in self.panel.findChildren(QWidget):
                    self.assert_inside(widget)
                self.assertLess(self.panel.btn_start.geometry().right(),
                                self.panel.btn_stop.geometry().left())
                for label in (self.panel.turn_label, self.panel.conf_label,
                              self.panel.best_label, self.panel.score_label):
                    self.assertGreaterEqual(label.contentsRect().width(),
                                            label.fontMetrics().horizontalAdvance(label.text()))
                    self.assertGreaterEqual(label.contentsRect().height(), label.fontMetrics().height())
                badge = self.panel.state_label
                self.assertGreaterEqual(badge.width() - 34,
                                        badge.fontMetrics().horizontalAdvance(badge.text()))
                for button in (self.panel.btn_start, self.panel.btn_stop):
                    self.assertGreaterEqual(button.width(), button.sizeHint().width())
        self.assertTrue(self.panel.message_label.wordWrap())
        self.assertIn("eşitleniyor", self.panel.message_label.toolTip())

    def test_buttons_emit_requests_without_owning_lifecycle(self):
        start = QSignalSpy(self.panel.start_requested)
        stop = QSignalSpy(self.panel.stop_requested)
        expand = QSignalSpy(self.panel.expand_requested)
        pin = QSignalSpy(self.panel.pin_requested)
        QTest.mouseClick(self.panel.btn_start, Qt.MouseButton.LeftButton)
        self.assertEqual(len(start), 1)
        self.assertTrue(self.panel.btn_start.isEnabled())
        self.panel.set_running(True)
        QTest.mouseClick(self.panel.btn_stop, Qt.MouseButton.LeftButton)
        QTest.mouseClick(self.panel.expand_button, Qt.MouseButton.LeftButton)
        QTest.mouseClick(self.panel.pin_check, Qt.MouseButton.LeftButton)
        self.assertEqual(len(stop), 1)
        self.assertEqual(len(expand), 1)
        self.assertEqual(list(pin), [[True]])
        self.assertIn("F8", self.panel.btn_start.toolTip())
        self.assertIn("F10", self.panel.btn_stop.toolTip())

    def test_pin_updates_have_no_request_loop_and_update_painted_switch(self):
        pin = QSignalSpy(self.panel.pin_requested)
        for value in (True, True, False, False, True):
            self.panel.set_pinned(value)
            self.assertEqual(self.panel.pin_check.isChecked(), value)
            self.assertEqual(self.panel.pin_check._progress, float(value))
        self.assertEqual(len(pin), 0)
        self.panel.pin_check.click()
        self.assertEqual(list(pin), [[False]])

    def test_autoplay_is_positive_live_and_controller_updates_do_not_emit(self):
        request = QSignalSpy(self.panel.autoplay_requested)
        self.assertFalse(self.panel.autoplay_check.isChecked())
        self.assertEqual(self.panel.policy_label.text(), "Sadece öneri")
        for enabled in (True, True, False):
            self.panel.set_autoplay(enabled)
            self.assertEqual(self.panel.autoplay_check.isChecked(), enabled)
            self.assertEqual(self.panel.autoplay_check._progress, float(enabled))
        self.assertEqual(len(request), 0)
        self.panel.set_running(True)
        self.assertTrue(self.panel.autoplay_check.isEnabled())
        self.panel.autoplay_check.click()
        self.assertEqual(list(request), [[True]])
        self.assertEqual(self.panel.policy_label.text(), "Otomatik oynatma")
        self.assertIn("Kapalı: sadece öneri", self.panel.autoplay_check.toolTip())
        self.panel.set_status({"suggest_only": True, "state": "bekliyor"})
        self.assertFalse(self.panel.autoplay_check.isChecked())
        self.assertEqual(self.panel.state_label.text(), "Sadece öneri")
        self.assertEqual(len(request), 1)

    def test_unresolved_orientation_hides_old_recommendations_until_confirmed(self):
        self.panel.set_best({"move": "e2e4", "san": "e4"})
        self.panel.set_status({"orientation_ready": False, "state": "bekliyor", "turn": "beyaz"})
        self.assertEqual(self.panel.state_label.text(), "Yön aranıyor")
        self.assertEqual(self.panel.state_label.tone, "#82918c")
        self.assertEqual(self.panel.best_label.text(), "—")
        self.assertEqual(self.panel.turn_label.text(), "Yön algılanıyor…")
        self.panel.set_best({"move": "e2e4", "san": "e4", "orientation_ready": False})
        self.assertEqual(self.panel.best_label.text(), "—")
        self.panel.set_best({"move": "e2e4", "san": "e4", "orientation_ready": True})
        self.assertEqual(self.panel.best_label.text(), "—")
        self.assertEqual(self.panel.state_label.text(), "Yön aranıyor")
        self.panel.set_status({"orientation_ready": True, "state": "analiz", "turn": "siyah"})
        self.panel.set_best({"move": "e2e4", "san": "e4", "orientation_ready": True})
        self.assertEqual(self.panel.best_label.text(), "e4")

    def test_worker_data_plain_text_and_recommendation_clear(self):
        self.panel.set_status({
            "state": "analiz", "turn": "beyaz", "our_turn": True,
            "confidence": 0.834, "message": "<b>Konum</b> okunuyor & doğrulanıyor.",
        })
        self.assertEqual(self.panel.state_label.text(), "Analiz")
        self.assertTrue(self.panel.state_label.busy)
        self.assertEqual(self.panel.state_label.tone, ACCENT)
        self.assertEqual(self.panel.turn_label.text(), "beyaz — senin sıran")
        self.assertEqual(self.panel.conf_label.text(), "Güven %83")
        self.assertEqual(self.panel.message_label.text(), "<b>Konum</b> okunuyor & doğrulanıyor.")
        for label in self.panel.findChildren(QLabel):
            self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
        self.panel.set_best({"move": "e2e4", "san": "e4", "score": "+0.25"})
        self.assertEqual(self.panel.best_label.text(), "e4")
        self.assertEqual(self.panel.score_label.text(), "+0.25")
        self.panel.set_best({"move": "a7a8q", "score": "#3"})
        self.assertEqual(self.panel.best_label.text(), "a7a8q")
        self.assertEqual(self.panel.score_label.text(), "#3")
        self.panel.set_best({"move": "", "san": "stale", "score": "+5.0"})
        self.assertEqual(self.panel.best_label.text(), "—")
        self.assertEqual(self.panel.score_label.text(), "—")
        self.assertEqual(self.panel.best_label.toolTip(), "")
        self.assertEqual(self.panel.score_label.toolTip(), "")

    def test_attention_result_fallbacks_and_confidence_bounds(self):
        self.panel.set_status({"state": "toparlanıyor", "turn": "siyah", "our_turn": False,
                               "message": ""})
        self.assertEqual(self.panel.state_label.text(), "Otomatik toparlama")
        self.assertEqual(self.panel.state_label.tone, GOLD)
        self.assertEqual(self.panel.turn_label.text(), "siyah — rakip")
        self.assertEqual(self.panel.message_label.text(), "Tahta takip ediliyor.")
        for reading, expected in ((2.0, 100), (-1.0, 0), (None, 0), ("bad", 0),
                                  (float("nan"), 0), (float("inf"), 0)):
            with self.subTest(confidence=reading):
                self.panel.set_status({"confidence": reading})
                self.assertEqual(self.panel.conf_label.text(), f"Güven %{expected}")
        self.panel.set_status({"state": "bitti", "game_over": True, "result": "1-0"})
        self.assertEqual(self.panel.message_label.text(), "Oyun bitti — 1-0")
        self.panel.set_status({"state": "yeniden eşitleniyor"})
        self.assertEqual(self.panel.state_label.text(), "Yeniden eşitleniyor")

    def test_partial_message_does_not_reset_state_turn_or_confidence(self):
        self.panel.set_status({"state": "analiz", "turn": "beyaz", "our_turn": True,
                               "confidence": 0.92})
        self.panel.set_status({"message": "Motor bekleniyor."})
        self.assertEqual(self.panel.state_label.text(), "Analiz")
        self.assertTrue(self.panel.state_label.busy)
        self.assertEqual(self.panel.turn_label.text(), "beyaz — senin sıran")
        self.assertEqual(self.panel.conf_label.text(), "Güven %92")

    def test_explanation_wraps_beneath_move_and_survives_status_updates(self):
        self.panel.set_best({"fen": "1r5k/P7/8/8/8/8/8/7K w - - 0 1",
                             "move": "a7b8q", "san": "axb8=Q+", "score": "+12.0"})
        explanation = self.panel.explanation_label
        self.assertIn("vezire terfi ettir", explanation.text())
        self.assertIn("Rakibin kalesini alırsın", explanation.text())
        self.assertTrue(explanation.wordWrap())
        self.assertEqual(explanation.toolTip(), explanation.text())
        for width, height in ((340, 260), (300, 200)):
            self.window.resize(width, height)
            self.app.processEvents()
            self.assertEqual(self.window.size(), QSize(width, height))
            self.assert_inside(explanation)
            self.assert_inside(self.panel.btn_stop)
            self.assertGreater(explanation.y(), self.panel.best_label.mapTo(self.panel, QPoint(0, 0)).y())
        self.window.resize(340, 260)
        self.app.processEvents()
        self.assertGreaterEqual(explanation.height(), explanation.heightForWidth(explanation.width()))
        text = explanation.text()
        self.panel.set_status({"state": "öneri", "message": "Motorun önerisi hazır."})
        self.assertEqual(explanation.text(), text)
        self.panel.set_best({"move": ""})
        self.assertEqual(explanation.toolTip(), "")
        self.assertNotIn("terfi", explanation.text())

    def test_stop_enable_lifecycle_stays_controller_driven(self):
        for running, stopping, enabled in (
            (False, False, (True, False)),
            (True, False, (False, True)),  # Includes engine preparation.
            (True, True, (False, False)),
            (False, True, (False, False)),  # Closing or cancelling without a worker.
            (False, False, (True, False)),
        ):
            with self.subTest(running=running, stopping=stopping):
                self.panel.set_running(running, stopping=stopping)
                # Late status packets must not reactivate a stopping control.
                self.panel.set_status({"state": "analiz", "confidence": 0.9})
                self.assertEqual((self.panel.btn_start.isEnabled(), self.panel.btn_stop.isEnabled()),
                                 enabled)
        self.panel.set_state("Durduruluyor", busy=True, tone=GOLD)
        self.assertEqual(self.panel.state_label.text(), "Durduruluyor")
        self.assertTrue(self.panel.state_label.busy)
        self.assertEqual(self.panel.state_label.tone, GOLD)

    def test_reduced_motion_reaches_all_shared_controls(self):
        self.panel.set_animations_enabled(True)
        self.panel.set_state("Analiz", busy=True)
        self.panel.set_pinned(True)
        self.panel.set_animations_enabled(False)
        for widget in (self.panel.state_label, self.panel.pin_check, self.panel.autoplay_check,
                       self.panel.expand_button, self.panel.btn_start, self.panel.btn_stop):
            self.assertFalse(widget.motion_enabled)
        for animation in self.panel.findChildren(QVariantAnimation):
            self.assertEqual(animation.state(), QVariantAnimation.State.Stopped)


if __name__ == "__main__":
    unittest.main(verbosity=2)
