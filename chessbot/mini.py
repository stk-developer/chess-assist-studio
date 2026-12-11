# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Compact native status view; MainWindow retains worker and settings ownership."""
from __future__ import annotations

import math

from PyQt6.QtCore import QSignalBlocker, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from .design import ACCENT, GOLD, MotionButton, PulseBadge, ToggleSwitch
from .branding import CREDIT
from .i18n import get_language, tr
from .move_text import explain_move
from .runtime_i18n import localize, source_text


_STATES = {
    "analiz": "Analiz",
    "izliyor": "Takipte",
    "hazır": "Hazır",
    "öneri": "Öneri hazır",
    "senkron": "Sıra doğrulandı",
    "toparlanıyor": "Otomatik toparlama",
    "sıra aranıyor": "Sıra belirleniyor",
    "renk aranıyor": "Yön aranıyor",
    "hamle bekleniyor": "Hamle bekleniyor",
    "hata": "Okuma sorunu",
    "bitti": "Oyun bitti",
    "bekliyor": "Bekliyor",
    "terfi": "Terfi seçimi",
}

_STYLE = """
QWidget#miniPanel { background: #0b100d; color: #e9eee9;
    font-family: 'Segoe UI'; font-size: 12px; }
QLabel { background: transparent; border: none; color: #82918c; font-size: 11px; }
QLabel#miniState { font-size: 11px; }
QLabel#miniTurn { color: #d8bb83; }
QLabel#miniConfidence { color: #a4b7a8; }
QLabel#miniExplanation { color: #d9e6d9; font-size: 11px; }
QLabel#miniCredit { color: #a4b7a8; font-size: 10px; }
QLabel[miniRole="caption"] { color: #94a58f; font-size: 9px; font-weight: 600;
    letter-spacing: 1px; }
QLabel#miniMove { color: #d9f8df; font-size: 26px; font-weight: 600; }
QLabel#miniScore { color: #8de8bb; font-size: 18px; font-weight: 600; }
QFrame#miniBest { border: 1px solid #3b5340; border-radius: 9px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #21362a, stop:1 #142019); }
"""


def _text(value) -> str:
    return "" if value is None else str(value)


def _bind(widget, source: str, setter: str = "setText"):
    bindings = getattr(widget, "_mini_bindings", None)
    if bindings is None:
        bindings = widget._mini_bindings = {}
    bindings[setter] = source
    getattr(widget, setter)(tr(source))
    return widget


def _button(source: str = "", **kwargs) -> MotionButton:
    widget = MotionButton(tr(source), **kwargs)
    _bind(widget, source)
    _bind(widget, source, "setAccessibleName")
    return widget


def _switch(source: str) -> ToggleSwitch:
    widget = ToggleSwitch(tr(source))
    _bind(widget, source)
    _bind(widget, source, "setAccessibleName")
    return widget


def _label(text: str, name: str = "", *, static=False, translate=True) -> QLabel:
    label = QLabel(tr(text) if translate else text)
    if static and translate:
        _bind(label, text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    # Dynamic readings must never widen the window or the stack's minimum size.
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


class MiniPanel(QWidget):
    """A 340 × 260 stack page, usable down to 300 × 200 logical pixels.

    All setters are GUI-thread presentation updates. Connect the request signals
    to MainWindow's existing actions; this page creates no shortcuts, workers,
    window flags, or saved settings. ``set_running(True, stopping=True)`` disables
    both run controls until the controller reports completion.
    """

    start_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    expand_requested = pyqtSignal()
    pin_requested = pyqtSignal(bool)
    autoplay_requested = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._syncing_pin = False
        self._syncing_autoplay = False
        self._orientation_ready = True
        self._animations_enabled = True
        self._last_state = ("Hazır", False, ACCENT)
        self._last_turn = ("", "")
        self._last_confidence = None
        self._last_message = ("Hazır olduğunda oturumu başlat.", {})
        self._last_best = None
        self._autoplay_enabled = False
        self.setObjectName("miniPanel")
        _bind(self, "Chess Assist — mini görünüm", "setAccessibleName")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(self.minimumSizeHint())
        self.resize(self.sizeHint())
        self.setStyleSheet(_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(5)
        self.state_label = PulseBadge(tr("Hazır"))
        self.state_label.setObjectName("miniState")
        self.state_label.setTextFormat(Qt.TextFormat.PlainText)
        self.state_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.state_label.setFixedHeight(30)
        _bind(self.state_label, "Durum", "setAccessibleName")
        header.addWidget(self.state_label, 1)

        self.pin_check = _switch("Önde")
        self.pin_check.setFixedSize(88, 30)
        self.pin_check.setStyleSheet("font-size: 11px;")
        _bind(self.pin_check, "Önde tut", "setAccessibleName")
        _bind(self.pin_check, "Pencereyi diğer uygulamaların önünde tut", "setToolTip")
        self.pin_check.toggled.connect(self._on_pin_toggled)
        header.addWidget(self.pin_check)

        self.expand_button = _button("", icon="arrow", role="ghost")
        self.expand_button.set_compact(True)
        self.expand_button.setFixedSize(30, 30)
        _bind(self.expand_button, "Tam görünüme dön", "setAccessibleName")
        _bind(self.expand_button, "Tam görünüme dön — tahta ve ayarlar", "setToolTip")
        self.expand_button.clicked.connect(lambda _checked=False: self.expand_requested.emit())
        header.addWidget(self.expand_button)
        layout.addLayout(header)

        policy = QHBoxLayout()
        policy.setSpacing(6)
        self.autoplay_check = _switch("Otomatik oynat")
        self.autoplay_check.setFixedSize(154, 26)
        self.autoplay_check.setStyleSheet("font-size: 11px;")
        _bind(self.autoplay_check, "Açık: hamleleri fareyle oynar. Kapalı: sadece öneri; fare hareket etmez. Oturum sırasında değiştirilebilir.", "setToolTip")
        self.autoplay_check.toggled.connect(self._on_autoplay_toggled)
        policy.addWidget(self.autoplay_check)
        self.policy_label = _label("Sadece öneri", "miniPolicy")
        self.policy_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        _bind(self.policy_label, "Oynatma davranışı", "setAccessibleName")
        policy.addWidget(self.policy_label, 1)
        layout.addLayout(policy)

        readings = QHBoxLayout()
        readings.setSpacing(8)
        self.turn_label = _label("—", "miniTurn")
        self.turn_label.setFixedHeight(16)
        _bind(self.turn_label, "Hamle sırası", "setAccessibleName")
        readings.addWidget(self.turn_label, 1)
        self.conf_label = _label("Güven —", "miniConfidence")
        self.conf_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.conf_label.setFixedSize(78, 16)
        self.conf_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        _bind(self.conf_label, "Tahta okuma güveni", "setAccessibleName")
        _bind(self.conf_label, "Ekrandaki taşları tanıma güveni", "setToolTip")
        readings.addWidget(self.conf_label)
        layout.addLayout(readings)

        recommendation = QFrame()
        recommendation.setObjectName("miniBest")
        recommendation.setFixedHeight(58)
        best = QGridLayout(recommendation)
        best.setContentsMargins(9, 4, 9, 4)
        best.setHorizontalSpacing(8)
        best.setVerticalSpacing(0)
        best.setColumnStretch(0, 2)
        best.setColumnStretch(1, 1)
        for column, title in enumerate(("ÖNERİLEN HAMLE", "SKOR")):
            caption = _label(title, static=True)
            caption.setProperty("miniRole", "caption")
            if column:
                caption.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            best.addWidget(caption, 0, column)
        self.best_label = _label("—", "miniMove")
        _bind(self.best_label, "Önerilen hamle, SAN", "setAccessibleName")
        self.best_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.score_label = _label("—", "miniScore")
        _bind(self.score_label, "Motor değerlendirmesi", "setAccessibleName")
        self.score_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        best.addWidget(self.best_label, 1, 0)
        best.addWidget(self.score_label, 1, 1)
        layout.addWidget(recommendation)

        self.explanation_label = _label("Hamle geldiğinde ne oynayacağın burada yazacak.", "miniExplanation")
        self.explanation_label.setWordWrap(True)
        self.explanation_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.explanation_label.setMinimumHeight(18)
        self.explanation_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        _bind(self.explanation_label, "Hamlenin açıklaması", "setAccessibleName")
        self.explanation_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.explanation_label, 2)

        self.message_label = _label("Hazır olduğunda oturumu başlat.", "miniMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.message_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.message_label.setMinimumHeight(0)
        _bind(self.message_label, "Oturum mesajı", "setAccessibleName")
        layout.addWidget(self.message_label, 1)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.btn_start = _button("Başlat", icon="play", role="primary", key="F8")
        self.btn_stop = _button("Durdur", icon="stop", role="danger", key="F10")
        _bind(self.btn_start, "Oturumu başlat — F8 başlat / durdur", "setToolTip")
        _bind(self.btn_stop, "Oturumu durdur — F10 acil durdur; F8 başlat / durdur", "setToolTip")
        self.btn_start.clicked.connect(lambda _checked=False: self.start_requested.emit())
        self.btn_stop.clicked.connect(lambda _checked=False: self.stop_requested.emit())
        for button in (self.btn_start, self.btn_stop):
            button.setFixedHeight(30)
            button.setStyleSheet("font-size: 11px;")
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            controls.addWidget(button, 1)
        layout.addLayout(controls)
        self.credit_label = _label(CREDIT, "miniCredit", translate=False)
        self.credit_label.setFixedHeight(14)
        self.credit_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.credit_label.setAccessibleName(CREDIT)
        layout.addWidget(self.credit_label)
        self.setTabOrder(self.pin_check, self.expand_button)
        self.setTabOrder(self.expand_button, self.autoplay_check)
        self.setTabOrder(self.autoplay_check, self.btn_start)
        self.setTabOrder(self.btn_start, self.btn_stop)
        self.set_running(False)
        self._fit_translated_controls()

    def sizeHint(self) -> QSize:
        return QSize(340, 260)

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 200)

    def retranslate(self) -> None:
        """Translate the current view without replaying actions or worker packets."""
        for widget in [self, *self.findChildren(QWidget)]:
            bindings = getattr(widget, "_mini_bindings", {})
            if bindings:
                with QSignalBlocker(widget):
                    for setter, source in bindings.items():
                        getattr(widget, setter)(tr(source))
                widget.updateGeometry()
        self.set_autoplay(self._autoplay_enabled)
        self.set_state(*self._last_state)
        self._render_turn()
        self._render_confidence()
        source, values = self._last_message
        self._render_message(source, **values)
        if self._last_best is not None:
            self._render_best(self._last_best)
        else:
            self.explanation_label.setText(tr("Hamle geldiğinde ne oynayacağın burada yazacak."))
        self._fit_translated_controls()

    def _fit_translated_controls(self) -> None:
        # Painted switches reserve 57 px for their track; allow the translated
        # caption its actual width while the adjacent labels remain shrinkable.
        for widget, minimum in ((self.pin_check, 88), (self.autoplay_check, 154)):
            widget.ensurePolished()
            width = widget.fontMetrics().horizontalAdvance(widget.text()) + 63
            widget.setFixedWidth(max(minimum, width))
        confidence_width = self.conf_label.fontMetrics().horizontalAdvance(self.conf_label.text()) + 4
        self.conf_label.setFixedWidth(max(78, confidence_width))
        self._fit_state_text()

    def _fit_state_text(self) -> None:
        full_text = localize(tr(self._last_state[0]))
        available = max(0, self.state_label.width() - 34)
        # Keep long recovery/orientation states readable at the smallest size;
        # the tooltip and accessibility description retain the complete text.
        for pixel_size in (11, 10):
            self.state_label.setStyleSheet(f"font-size: {pixel_size}px;")
            self.state_label.ensurePolished()
            if self.state_label.fontMetrics().horizontalAdvance(full_text) <= available:
                break
        self.state_label.setText(self.state_label.fontMetrics().elidedText(
            full_text, Qt.TextElideMode.ElideRight, available))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "state_label"):
            self._fit_state_text()

    def set_status(self, status: dict) -> None:
        if "suggest_only" in status:
            self.set_autoplay(not bool(status["suggest_only"]))
        if "orientation_ready" in status:
            self._orientation_ready = bool(status["orientation_ready"])
        if not self._orientation_ready:
            self.set_state("Yön aranıyor", tone="#82918c")
            self._render_turn()
            self.set_best({"move": ""})
        if "state" in status:
            state = _text(status.get("state")).strip()
            display = _STATES.get(state, state.capitalize() or "Hazır")
            self.set_state(display, busy=state in ("analiz", "toparlanıyor", "sıra aranıyor", "renk aranıyor"),
                           tone=GOLD if state in ("toparlanıyor", "sıra aranıyor", "renk aranıyor", "hamle bekleniyor", "hata", "terfi") else ACCENT)
            if not self._orientation_ready:
                self.set_state("Yön aranıyor", tone="#82918c")
            elif status.get("suggest_only") and state in ("öneri", "bekliyor", "hazır"):
                self.set_state("Sadece öneri", tone="#82918c")

        turn = _text(status.get("turn"))
        if "turn" in status and self._orientation_ready:
            suffix = (" — son doğrulanan" if status.get("tracking_ready") is False else
                      "senin sıran" if status.get("our_turn") else "rakip")
            self._last_turn = (turn, suffix)
            self._render_turn()

        try:
            confidence = float(status.get("confidence") or 0.0)
        except (TypeError, ValueError, OverflowError):
            confidence = 0.0
        if not math.isfinite(confidence):
            confidence = 0.0
        percent = max(0, min(100, round(confidence * 100)))
        if "confidence" in status:
            self._last_confidence = percent
            self._render_confidence()

        message = _text(status.get("message")) or "Tahta takip ediliyor."
        if status.get("game_over") and status.get("result"):
            self._render_message("Oyun bitti — {result}", result=status["result"])
        elif "message" in status or status.get("game_over"):
            self._render_message(message)

    def _render_turn(self) -> None:
        if not self._orientation_ready:
            self.turn_label.setText(tr("Yön algılanıyor…"))
            self.turn_label.setToolTip(tr("Alttaki taşların rengi belirleniyor."))
            return
        turn, suffix = self._last_turn
        display = localize(tr(turn))
        if turn:
            display += tr(suffix) if suffix == " — son doğrulanan" else " — " + tr(suffix)
        self.turn_label.setText(display or "—")
        self.turn_label.setToolTip(display)

    def _render_confidence(self) -> None:
        self.conf_label.setText(tr("Güven —") if self._last_confidence is None else
                                tr("Güven %{percent}", percent=self._last_confidence))
        confidence_width = self.conf_label.fontMetrics().horizontalAdvance(self.conf_label.text()) + 4
        self.conf_label.setFixedWidth(max(78, confidence_width))

    def _render_message(self, source: str, **values) -> None:
        source = source_text(source)
        self._last_message = (source, values)
        message = localize(tr(source, **values))
        self.message_label.setText(message)
        self.message_label.setToolTip(message)

    def set_best(self, best: dict) -> None:
        # Status confirms orientation; an older queued best move cannot confirm it.
        if best.get("orientation_ready") is False:
            self._orientation_ready = False
        if "suggest_only" in best:
            self.set_autoplay(not bool(best["suggest_only"]))
        move = _text(best.get("move")).strip()
        if not self._orientation_ready:
            move = ""
        self._last_best = dict(best, move=move)
        self._render_best(self._last_best)

    def _render_best(self, best: dict) -> None:
        move = _text(best.get("move")).strip() if self._orientation_ready else ""
        san = (_text(best.get("san")).strip() or move) if move else ""
        score = _text(best.get("score")).strip() if move else ""
        self.best_label.setText(san or "—")
        self.best_label.setToolTip(f"{san} · {move}" if san else "")
        self.score_label.setText(score or "—")
        self.score_label.setToolTip(score)
        explanation = ""
        if move:
            fen = _text(best.get("fen"))
            if fen:
                explanation = explain_move(fen, move, language=get_language())
            explanation = explanation or tr(_text(best.get("explanation")))
        self.explanation_label.setText(explanation or (f"{move[:2]} → {move[2:4]}" if move
                                                      else tr("Yeni hamle önerisi bekleniyor.")))
        self.explanation_label.setToolTip(explanation)

    def set_state(self, text: str, busy: bool = False, tone: str = ACCENT) -> None:
        source = source_text(_text(text))
        # Controller messages may already be localized; retain their source for
        # a later switch even when no new status packet arrives in the meantime.
        self._last_state = (source, busy, tone)
        self.state_label.setText(localize(tr(source)))
        self.state_label.setToolTip(localize(tr(source)))
        self.state_label.setAccessibleDescription(localize(tr(source)))
        self.state_label.set_activity(busy, tone)
        if self.isVisible():
            self._fit_state_text()

    def set_running(self, running: bool, stopping: bool = False) -> None:
        self.btn_start.setEnabled(not running and not stopping)
        self.btn_stop.setEnabled(bool(running) and not stopping)
        self.autoplay_check.setEnabled(not stopping)

    def set_autoplay(self, enabled: bool) -> None:
        self._autoplay_enabled = bool(enabled)
        self._syncing_autoplay = True
        try:
            self.autoplay_check.setChecked(bool(enabled))
            caption = "Otomatik oynatma" if enabled else "Sadece öneri"
            self.policy_label.setText(tr(caption))
            self.policy_label.setToolTip(tr(caption) + tr(" · fare açık" if enabled else " · fare kapalı"))
        finally:
            self._syncing_autoplay = False

    def _on_autoplay_toggled(self, enabled: bool) -> None:
        if not self._syncing_autoplay:
            self.set_autoplay(enabled)
            self.autoplay_requested.emit(enabled)

    def set_pinned(self, pinned: bool) -> None:
        # Allow ToggleSwitch's own toggled handler to update its painted state.
        # Only outward requests are suppressed during controller-driven updates.
        self._syncing_pin = True
        try:
            self.pin_check.setChecked(bool(pinned))
        finally:
            self._syncing_pin = False

    def _on_pin_toggled(self, pinned: bool) -> None:
        if not self._syncing_pin:
            self.pin_requested.emit(pinned)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)
        for widget in (self.state_label, self.pin_check, self.autoplay_check, self.expand_button,
                       self.btn_start, self.btn_stop):
            widget.set_animations_enabled(self._animations_enabled)
