# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Qt design primitives for Chess Assist Studio; no web runtime is required."""
from __future__ import annotations

import math

from PyQt6.QtCore import (
    QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QGraphicsOpacityEffect, QLabel, QProgressBar, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

INK = "#e9eee9"
MUTED = "#82918c"
ACCENT = "#8de8bb"
GOLD = "#d8bb83"

_PATHS = {
    "board": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/>',
    "corners": '<path d="M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m8 0h4a1 1 0 0 0 1-1v-4"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
    "knight": '<path d="M5 20h14M6 17h12c-1-3-1-6 0-9l-4-5-2 3-5 3-2 5h5l2-3M10 17c0-3 2-4 4-5"/><path d="M13.5 7h.01"/>',
    "spark": '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3ZM20 2v4m-2-2h4"/>',
    "terminal": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m7 9 3 3-3 3m6 0h4"/>',
    "play": '<path d="m8 5 11 7-11 7V5Z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "download": '<path d="M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="3"/><path d="M9 1v5m6-5v5m-6 12v5m6-5v5M1 9h5m-5 6h5m12-6h5m-5 6h5"/><rect x="10" y="10" width="4" height="4" rx="1"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "chevron": '<path d="m9 5 7 7-7 7"/>',
    "compact": '<path d="M8 3H4a1 1 0 0 0-1 1v4m13-5h4a1 1 0 0 1 1 1v4M3 16v4a1 1 0 0 0 1 1h4m8 0h4a1 1 0 0 0 1-1v-4M8 8l3 3m5-3-3 3m-5 5 3-3m5 3-3-3"/>',
    "trash": '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
}


def symbol(name: str, color: str = MUTED, size: int = 24) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
           f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.6" '
           f'stroke-linecap="round" stroke-linejoin="round">{_PATHS[name]}</svg>')
    # Rasterize at 2x too: QIcon selects the sharp asset for Windows scaling.
    icon = QIcon()
    renderer = QSvgRenderer(svg.encode())
    for ratio in (1, 2, 3):
        pixmap = QPixmap(size * ratio, size * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(ratio)
        icon.addPixmap(pixmap)
    return icon


def _mix(first: str, second: str, amount: float) -> QColor:
    a, b = QColor(first), QColor(second)
    t = max(0.0, min(1.0, amount))
    return QColor(*(round(x + (y - x) * t) for x, y in
                    zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


class MotionButton(QPushButton):
    """Keyboard-accessible native button, with painted hover and click feedback."""

    def __init__(self, text: str = "", *, icon: str = "", role: str = "secondary",
                 key: str = "", parent=None):
        super().__init__(text, parent)
        self.role, self.symbol_name, self.key = role, icon, key
        self.motion_enabled = True
        self._hover = 0.0
        self._ripple = 1.0
        self._origin = QPointF()
        self._compact = False
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover)
        self._click_anim = QVariantAnimation(self)
        self._click_anim.setDuration(360)
        self._click_anim.valueChanged.connect(self._set_ripple)
        self.setMinimumHeight(42)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)
        self._icons = {c: symbol(icon, c, 20) for c in (INK, ACCENT, "#14271d", MUTED)} if icon else {}

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = bool(enabled)
        if not enabled:
            self._hover_anim.stop()
            self._click_anim.stop()
            self._ripple = 1.0
            self._hover = float(self.underMouse())
            self.update()

    def set_compact(self, compact: bool) -> None:
        if self._compact != compact:
            self._compact = compact
            self.setToolTip(self.text() if compact else "")
            self.updateGeometry()
            self.update()

    def sizeHint(self) -> QSize:
        if self._compact:
            return QSize(48, 44)
        width = self.fontMetrics().horizontalAdvance(self.text()) + 32
        width += 27 if self.symbol_name else 0
        width += 35 if self.key else 0
        return QSize(width, 44)

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _set_ripple(self, value) -> None:
        self._ripple = float(value)
        self.update()

    def enterEvent(self, event) -> None:
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        if self.motion_enabled and self.isVisible():
            self._hover_anim.setStartValue(self._hover)
            self._hover_anim.setEndValue(target)
            self._hover_anim.start()
        else:
            self._set_hover(target)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.motion_enabled:
            self._origin = event.position()
            self._click_anim.stop()
            self._click_anim.setStartValue(0.0)
            self._click_anim.setEndValue(1.0)
            self._click_anim.start()
        super().mousePressEvent(event)

    def hideEvent(self, event) -> None:
        self._hover_anim.stop()
        self._click_anim.stop()
        self._hover, self._ripple = 0.0, 1.0
        super().hideEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        active = self.isChecked()
        hover = self._hover if self.isEnabled() else 0.0
        roles = {
            "primary": ("#8de8bb", "#b4f6d5", "#a7eec8"),
            "danger": ("#251a1c", "#48292d", "#583038"),
            "ghost": ("#0d1210", "#1b2520", "#2a3931"),
            "nav": ("#0d1210", "#19231e", "#293a30"),
        }
        base, over, border = roles.get(self.role, ("#19201c", "#24342a", "#34473a"))
        if self.role in ("nav", "mode") and active:
            base, over, border = "#1d3227", "#294a37", "#3b5e48"
        if not self.isEnabled():
            base, over, border = "#121814", "#121814", "#202b24"
        painter.setPen(QPen(QColor(border), 1))
        if self.role == "nav" and not active and hover == 0:
            painter.setPen(Qt.PenStyle.NoPen)
        fill = _mix(base, over, hover)
        if self.isDown():
            fill = fill.darker(112)
        painter.setBrush(fill)
        painter.drawRoundedRect(bounds, 9, 9)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 9, 9)
        painter.setClipPath(clip)
        if self._ripple < 1 and self.isEnabled():
            glow = QColor("#c6ffe1")
            glow.setAlpha(round((1 - self._ripple) * 30))
            painter.setBrush(glow)
            painter.setPen(Qt.PenStyle.NoPen)
            radius = self._ripple * math.hypot(self.width(), self.height())
            painter.drawEllipse(self._origin, radius, radius)
        if self.role == "primary" and hover:
            gradient = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
            gradient.setColorAt(0, QColor(255, 255, 255, round(hover * 45)))
            gradient.setColorAt(1, QColor(255, 255, 255, 0))
            painter.fillPath(clip, gradient)
        painter.setClipping(False)
        color = "#14271d" if self.role == "primary" else ACCENT if active else INK
        if not self.isEnabled():
            color = MUTED
            painter.setOpacity(0.43)
        font = self.font()
        font.setWeight(QFont.Weight.DemiBold if self.role != "nav" or active else QFont.Weight.Normal)
        painter.setFont(font)
        icon_size = 19
        if self._compact:
            if self.symbol_name:
                self._icons[color].paint(painter, int((self.width() - icon_size) / 2),
                                          int((self.height() - icon_size) / 2), icon_size, icon_size)
        else:
            text_width = painter.fontMetrics().horizontalAdvance(self.text())
            group = text_width + (27 if self.symbol_name else 0) + (37 if self.key else 0)
            x = 14 if self.role == "nav" else max(14, (self.width() - group) / 2)
            if self.symbol_name:
                self._icons[color].paint(painter, int(x), int((self.height() - icon_size) / 2),
                                          icon_size, icon_size)
                x += 27
            painter.setPen(QColor(color))
            painter.drawText(QRectF(x, 0, text_width + 2, self.height()),
                             Qt.AlignmentFlag.AlignVCenter, self.text())
            if self.key:
                key_rect = QRectF(x + text_width + 10, (self.height() - 21) / 2, 27, 21)
                painter.setPen(QPen(QColor(color), 0.6))
                painter.setBrush(QColor(0, 0, 0, 8))
                painter.drawRoundedRect(key_rect, 4, 4)
                font.setPixelSize(10)
                painter.setFont(font)
                painter.drawText(key_rect, Qt.AlignmentFlag.AlignCenter, self.key)
        if self.hasFocus():
            painter.setOpacity(1)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(ACCENT), 1.5, Qt.PenStyle.DotLine))
            painter.drawRoundedRect(bounds.adjusted(3, 3, -3, -3), 6, 6)


class ToggleSwitch(QCheckBox):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.motion_enabled = True
        self._progress = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_progress)
        self.toggled.connect(self._toggle)
        self.setMinimumHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(text)

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = enabled
        if not enabled:
            self._anim.stop()
            self._set_progress(float(self.isChecked()))

    def _set_progress(self, value) -> None:
        self._progress = float(value)
        self.update()

    def _toggle(self, checked: bool) -> None:
        self._anim.stop()
        if self.motion_enabled and self.isVisible():
            self._anim.setStartValue(self._progress)
            self._anim.setEndValue(float(checked))
            self._anim.start()
        else:
            self._set_progress(float(checked))

    def hitButton(self, point) -> bool:
        return self.rect().contains(point)

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 65, 38)

    def hideEvent(self, event) -> None:
        self._anim.stop()
        self._progress = float(self.isChecked())
        super().hideEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.38)
        p.setFont(self.font())
        p.setPen(QColor(INK))
        p.drawText(QRectF(0, 0, max(0, self.width() - 57), self.height()),
                   Qt.AlignmentFlag.AlignVCenter, self.text())
        rect = QRectF(self.width() - 42, (self.height() - 22) / 2, 40, 22)
        p.setPen(QPen(_mix("#3b4840", "#8de8bb", self._progress), 1))
        p.setBrush(_mix("#202b24", "#6ac491", self._progress))
        p.drawRoundedRect(rect, 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_mix("#a2b0a6", "#10271a", self._progress))
        x = rect.x() + 4 + self._progress * 18
        p.drawEllipse(QRectF(x, rect.y() + 4, 14, 14))
        if self.hasFocus():
            p.setPen(QPen(QColor(ACCENT), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 5, 5)


class PulseBadge(QLabel):
    def __init__(self, text: str = "Hazır", parent=None):
        super().__init__(text, parent)
        self.tone = ACCENT
        self.busy = False
        self.motion_enabled = True
        self._phase = 0.0
        self._pulse = QVariantAnimation(self)
        self._pulse.setDuration(1800)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setLoopCount(-1)
        self._pulse.valueChanged.connect(self._advance)
        self.setMinimumHeight(30)

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 45, 32)

    def set_activity(self, busy: bool = False, tone: str = ACCENT) -> None:
        self.busy, self.tone = busy, tone
        self._refresh_animation()
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = enabled
        self._refresh_animation()

    def _advance(self, value) -> None:
        self._phase = float(value)
        self.update()

    def _refresh_animation(self) -> None:
        if (self.busy and self.motion_enabled and self.isVisible() and
                not self.window().isMinimized() and
                QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive):
            if self._pulse.state() != QVariantAnimation.State.Running:
                self._pulse.start()
        else:
            self._pulse.stop()
            self._phase = 0.0

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_animation()

    def hideEvent(self, event) -> None:
        self._pulse.stop()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowStateChange):
            self._refresh_animation()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor("#2b3e31"), 1))
        p.setBrush(QColor("#15231b"))
        p.drawRoundedRect(rect, 15, 15)
        center = QPointF(15, self.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        if self.busy and self.motion_enabled:
            glow = QColor(self.tone)
            glow.setAlpha(round(70 * (1 - self._phase)))
            p.setBrush(glow)
            radius = 4 + 5 * self._phase
            p.drawEllipse(center, radius, radius)
        p.setBrush(QColor(self.tone))
        p.drawEllipse(center, 3, 3)
        p.setFont(self.font())
        p.setPen(QColor(self.tone))
        p.drawText(QRectF(27, 0, self.width() - 34, self.height()),
                   Qt.AlignmentFlag.AlignVCenter, self.text())


class TransitionCover(QLabel):
    def mousePressEvent(self, event) -> None:
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()

    def keyPressEvent(self, event) -> None:
        event.accept()

    def keyReleaseEvent(self, event) -> None:
        event.accept()


class AnimatedStack(QStackedWidget):
    """Crossfade a temporary outgoing snapshot; actual pages keep native controls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.motion_enabled = True
        self._cover: QLabel | None = None
        self._focus_after = None
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(230)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.valueChanged.connect(self._advance)
        self._fade.finished.connect(self._clear_cover)

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = bool(enabled)
        if not enabled:
            self._clear_cover()

    def _clear_cover(self) -> None:
        self._fade.stop()
        if self._cover:
            restore = self._cover.hasFocus()
            self._cover.hide()
            self._cover.deleteLater()
            self._cover = None
            if restore and self._focus_after is not None and self._focus_after.isEnabled():
                self._focus_after.setFocus(Qt.FocusReason.OtherFocusReason)
        self._focus_after = None

    def _advance(self, value) -> None:
        if self._cover:
            self._cover.graphicsEffect().setOpacity(float(value))
            self._cover.move(round((1 - float(value)) * -10), 0)

    def setCurrentIndex(self, index: int) -> None:
        if index == self.currentIndex() or not 0 <= index < self.count():
            return
        self._clear_cover()
        snapshot = None
        if self.motion_enabled and self.isVisible() and self.currentWidget():
            snapshot = self.currentWidget().grab()
        super().setCurrentIndex(index)
        if snapshot is not None:
            cover = TransitionCover(self)
            cover.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._focus_after = QApplication.focusWidget()
            cover.setPixmap(snapshot)
            cover.setGeometry(self.rect())
            effect = QGraphicsOpacityEffect(cover)
            effect.setOpacity(1)
            cover.setGraphicsEffect(effect)
            self._cover = cover
            cover.show()
            cover.raise_()
            cover.setFocus(Qt.FocusReason.OtherFocusReason)
            self._fade.setStartValue(1.0)
            self._fade.setEndValue(0.0)
            self._fade.start()

    def resizeEvent(self, event) -> None:
        self._clear_cover()
        super().resizeEvent(event)

    def hideEvent(self, event) -> None:
        self._clear_cover()
        super().hideEvent(event)


class ConfidenceMeter(QProgressBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 100)
        self.setFixedHeight(24)
        self.motion_enabled = True
        self._visual = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._advance)

    def _advance(self, value) -> None:
        self._visual = float(value)
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = enabled
        if not enabled:
            self._anim.stop()
            self._visual = float(max(0, self.value()))
            self.update()

    def setValue(self, value: int) -> None:
        if self.value() == value:
            return
        super().setValue(value)
        self._anim.stop()
        if self.motion_enabled and self.isVisible():
            self._anim.setStartValue(float(self._visual))
            self._anim.setEndValue(float(value))
            self._anim.start()
        else:
            self._advance(value)

    def hideEvent(self, event) -> None:
        self._anim.stop()
        self._visual = float(max(0, self.value()))
        super().hideEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0, (self.height() - 5) / 2, max(1, self.width() - 52), 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#26342c"))
        p.drawRoundedRect(track, 2.5, 2.5)
        color = ACCENT if self.value() >= 65 else GOLD
        p.setBrush(QColor(color))
        fill = QRectF(track)
        fill.setWidth(track.width() * max(0, self._visual) / 100)
        p.drawRoundedRect(fill, 2.5, 2.5)
        p.setPen(QColor(color))
        p.setFont(self.font())
        label = f"{max(0, self.value())}%" if self.value() > 0 else "—"
        p.drawText(QRectF(self.width() - 46, 0, 46, self.height()),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)


class ArrowSample(QWidget):
    """A live style sample; it uses exactly the desktop arrow's style settings."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.color, self.stroke, self.alpha, self.highlights = ACCENT, 9, 85, True
        self.setMinimumHeight(170)
        self.setMinimumWidth(180)
        self.setMaximumHeight(250)

    def set_style(self, color: str, width: int, opacity: int, highlights: bool) -> None:
        self.color, self.stroke, self.alpha = color, width, opacity
        self.highlights = highlights
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 14
        size = side / 4
        left, top = (self.width() - side) / 2, (self.height() - side) / 2
        path = QPainterPath()
        path.addRoundedRect(QRectF(left, top, side, side), 12, 12)
        p.setClipPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        for rank in range(4):
            for file in range(4):
                p.setBrush(QColor("#b9c5b6" if (rank + file) % 2 == 0 else "#536656"))
                p.drawRect(QRectF(left + size * file, top + size * rank, size, size))
        color = QColor(self.color)
        if not color.isValid():
            color = QColor(ACCENT)
        if self.highlights:
            fill = QColor(color)
            fill.setAlpha(90)
            p.setBrush(fill)
            p.drawRect(QRectF(left + size, top + 3 * size, size, size))
            p.drawRect(QRectF(left + 2 * size, top, size, size))
        color.setAlpha(round(255 * self.alpha / 100))
        a, b = QPointF(left + size * 1.5, top + size * 3.5), QPointF(left + size * 2.5, top + size * 0.5)
        vx, vy = b.x() - a.x(), b.y() - a.y()
        length = math.hypot(vx, vy)
        ux, uy = vx / length, vy / length
        head = size * 0.44
        end = QPointF(b.x() - ux * head * 0.6, b.y() - uy * head * 0.6)
        p.setPen(QPen(color, self.stroke * size / 64, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(a, end)
        triangle = QPainterPath(b)
        triangle.lineTo(b.x() - ux * head - uy * head * 0.53,
                        b.y() - uy * head + ux * head * 0.53)
        triangle.lineTo(b.x() - ux * head + uy * head * 0.53,
                        b.y() - uy * head - ux * head * 0.53)
        triangle.closeSubpath()
        p.fillPath(triangle, color)


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.motion_enabled = True
        self._dismissing = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(300)
        layout.addWidget(self.label)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(170)
        self._fade.valueChanged.connect(lambda value: self._effect.setOpacity(float(value)))
        self._fade.finished.connect(self._finished)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self.hide()

    def set_animations_enabled(self, enabled: bool) -> None:
        self.motion_enabled = enabled
        if not enabled:
            self._fade.stop()
            if self._dismissing:
                self.hide()
                return
            self._effect.setOpacity(1)

    def notify(self, text: str) -> None:
        self._fade.stop()
        self._dismissing = False
        self.label.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        if self.motion_enabled:
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
        else:
            self._effect.setOpacity(1)
        self._timer.start(2400)

    def reposition(self) -> None:
        self.move(max(12, self.parentWidget().width() - self.width() - 26),
                  max(12, self.parentWidget().height() - self.height() - 108))

    def dismiss(self) -> None:
        self._timer.stop()
        self._dismissing = True
        self._fade.stop()
        if self.motion_enabled:
            self._fade.setStartValue(self._effect.opacity())
            self._fade.setEndValue(0.0)
            self._fade.start()
        else:
            self.hide()

    def _finished(self) -> None:
        if self._fade.endValue() == 0.0:
            self.hide()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        self._fade.stop()
        self._dismissing = False
        # Parent hiding (e.g. toggling topmost) must not resurrect an expired toast.
        self.hide()
        super().hideEvent(event)


STYLESHEET = """
QMainWindow, QWidget#studioRoot { background: #0b100d; }
QWidget { color: #e9eee9; font-family: 'Segoe UI'; font-size: 12px; }
QWidget:disabled { color: #647268; }
QFrame#sidebar { background: #0d1210; border-right: 1px solid #243027; }
QFrame#contentShell, QStackedWidget, QScrollArea, QWidget#page { background: transparent; border: none; }
QFrame#card { background: #121a15; border: 1px solid #28362c; border-radius: 14px; }
QFrame#boardCard { background: #101812; border: 1px solid #2c3d30; border-radius: 14px; }
QFrame#bestCard { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #21362a,stop:0.6 #19291f,stop:1 #142019); border: 1px solid #3b5340; border-radius: 14px; }
QFrame#footer { background: #0d1510; border-top: 1px solid #28362c; }
QFrame#step { background: #172119; border: 1px solid #2a3b2d; border-radius: 10px; }
QFrame#toast { background: #223c2b; border: 1px solid #5b8864; border-radius: 10px; }
QLabel { background: transparent; border: none; }
QLabel[role="eyebrow"] { color: #94a58f; font-size: 10px; font-weight: 600; letter-spacing: 1.4px; }
QLabel[role="title"] { color: #f1f2e8; font-size: 26px; font-weight: 600; letter-spacing: -0.6px; }
QLabel[role="heading"] { color: #e8eddf; font-size: 16px; font-weight: 600; }
QLabel[role="muted"] { color: #8b9c90; font-size: 12px; }
QLabel[role="small"] { color: #7a8d7f; font-size: 10px; }
QLabel[role="gold"] { color: #d8bb83; font-size: 11px; }
QLabel#bestMove { font-family:'Segoe UI Variable','Segoe UI'; font-size: 49px; font-weight: 600; color: #d9f8df; letter-spacing: -2px; }
QLabel#score { color: #8de8bb; font-size: 21px; font-weight: 600; }
QLabel#variation { font-family:'Cascadia Code','Consolas'; font-size: 12px; color: #c1d1c2; line-height: 1.6; }
QLabel#brand { font-size: 17px; font-weight: 700; letter-spacing: 1.1px; color: #eef3e5; }
QLabel#monogram { background: #273b2b; border: 1px solid #3d5540; border-radius: 11px; padding: 9px; }
QLabel#modeCaption { background: #23372a; color: #a4d4ad; padding: 4px 9px; border-radius: 6px; font-size: 10px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
 background: #0e1610; border: 1px solid #334637; border-radius: 7px;
 color: #dfe7d9; padding: 7px 10px; min-height: 20px; selection-background-color: #345b3e;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: #8de8bb; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { color:#627066; border-color:#253329; }
QComboBox { padding-right: 28px; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { width: 0px; height: 0px; border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid #8b9c90; }
QComboBox QAbstractItemView { background: #17251b; color:#e1e9dc; border:1px solid #435a47; selection-background-color:#304b37; padding:6px; outline:0; }
QSpinBox::up-button, QDoubleSpinBox::up-button { width:17px; subcontrol-origin: border; subcontrol-position:top right; border:none; background:#223026; border-top-right-radius:7px; }
QSpinBox::down-button, QDoubleSpinBox::down-button { width:17px; subcontrol-origin:border; subcontrol-position:bottom right; border:none; background:#223026; border-bottom-right-radius:7px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { width:0; height:0; border-left:3px solid transparent; border-right:3px solid transparent; border-bottom:4px solid #b2c4b4; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { width:0; height:0; border-left:3px solid transparent; border-right:3px solid transparent; border-top:4px solid #b2c4b4; }
QPlainTextEdit { background:#0b120e; color:#a8bfad; border:1px solid #2e4232; border-radius:10px; padding:12px; font-family:'Cascadia Code','Consolas'; font-size:11px; selection-background-color:#335940; }
QScrollBar:vertical { background:transparent; width:7px; margin:5px 0; }
QScrollBar::handle:vertical { background:#3d5141; min-height:36px; border-radius:3px; }
QScrollBar::handle:vertical:hover { background:#6a8771; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }
QToolTip { background:#23382a; border:1px solid #4d6a53; color:#e3eddf; padding:7px; border-radius:5px; }
QMessageBox, QInputDialog { background:#101b13; }
QMessageBox QPushButton, QInputDialog QPushButton { background:#253e2c; border:1px solid #516f55; padding:8px 15px; border-radius:7px; min-width:65px; }
QMessageBox QPushButton:focus, QInputDialog QPushButton:focus { border-color:#8de8bb; }
"""
