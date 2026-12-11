# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import ctypes

import chess
import chess.svg
from PyQt6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QObject, QPointF, QRect, QRectF, QSize,
    QThread, QTimer, Qt, QVariantAnimation, pyqtSignal,
)
from PyQt6.QtGui import (
    QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen,
    QPolygonF,
)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QDialog, QSizePolicy, QWidget

from .automation import BoardGeometry
from .branding import CREDIT
from .i18n import tr
from .runtime_i18n import localize
from .config import ENGINES_DIR
from .engine_setup import download_latest_stockfish, find_local_engine, probe_engine
from .vision import Profile
from .platform_windows import exclude_from_capture, monitor_rects


def physical_to_qt(x: float, y: float, monitors=None) -> QPointF:
    """Convert relative to a monitor origin; global positions must not be divided."""
    monitors = monitor_rects() if monitors is None else monitors
    screens = QGuiApplication.screens()
    for screen in screens:
        bounds = monitors.get(screen.name())
        if bounds and bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3]:
            geo = screen.geometry()
            dpr = screen.devicePixelRatio()
            return QPointF(geo.x() + (x - bounds[0]) / dpr,
                           geo.y() + (y - bounds[1]) / dpr)
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return QPointF(x, y)
    bounds = monitors.get(screen.name(), (0, 0, 0, 0))
    geo = screen.geometry()
    dpr = screen.devicePixelRatio()
    return QPointF(geo.x() + (x - bounds[0]) / dpr,
                   geo.y() + (y - bounds[1]) / dpr)


class BoardPreview(QWidget):
    """Scalable vector board with short, state-driven position transitions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.board = chess.Board()
        self.move = None
        self.orientation = chess.WHITE
        self.color = "#43e6ac"
        self.renderer = QSvgRenderer(self)
        self._previous_renderer = QSvgRenderer(self)
        self._render_key = None
        self._has_previous = False
        self._transition_progress = 1.0
        self._animations_enabled = True
        self._transition = QVariantAnimation(self)
        self._transition.setDuration(180)
        self._transition.setStartValue(0.0)
        self._transition.setEndValue(1.0)
        self._transition.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._transition.valueChanged.connect(self._advance_transition)
        self._transition.finished.connect(self._finish_transition)
        self.setMinimumSize(230, 230)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.retranslate()
        self._refresh()

    def retranslate(self) -> None:
        self.setAccessibleName(tr("Satranç tahtası"))
        self.setToolTip(tr("Takip edilen konum ve motorun önerdiği hamle"))

    def sizeHint(self) -> QSize:
        return QSize(360, 360)

    def minimumSizeHint(self) -> QSize:
        return QSize(230, 230)

    def set_position(self, fen: str, orientation: str = "white") -> None:
        try:
            board = chess.Board(fen) if fen else chess.Board()
        except ValueError:
            return
        if board.fen() != self.board.fen():
            self.move = None
        self.board = board
        self.orientation = chess.BLACK if orientation == "black" else chess.WHITE
        self._refresh()

    def set_move(self, uci: str = "", color: str | None = None) -> None:
        try:
            self.move = chess.Move.from_uci(uci) if uci else None
        except ValueError:
            self.move = None
        if color and QColor(color).isValid():
            self.color = color
        self._refresh()

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)
        if not self._animations_enabled:
            self._finish_transition()

    def _can_animate(self) -> bool:
        return (self._animations_enabled and self.isVisible() and self.isEnabled()
                and self.window().isActiveWindow() and not self.window().isMinimized()
                and QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive)

    def _advance_transition(self, value) -> None:
        if not self._can_animate():
            self._finish_transition()
            return
        self._transition_progress = float(value)
        self.update()

    def _finish_transition(self) -> None:
        self._transition.stop()
        changed = self._has_previous
        self._has_previous = False
        self._transition_progress = 1.0
        if changed:
            self.update()

    def _refresh(self) -> None:
        arrow_color = QColor(self.color)
        if not arrow_color.isValid():
            arrow_color = QColor("#43e6ac")
        key = (self.board.board_fen(), self.orientation,
               self.move.uci() if self.move else "",
               arrow_color.rgba() if self.move else None)
        if key == self._render_key:
            return
        previous_key = self._render_key
        # Orientation and style changes are immediate; only real board/move changes fade.
        animate = (previous_key is not None and previous_key[1] == key[1]
                   and (previous_key[0] != key[0] or previous_key[2] != key[2])
                   and self._can_animate())
        svg_color = arrow_color.name()
        if arrow_color.alpha() != 255:
            svg_color += f"{arrow_color.alpha():02x}"
        arrows = [chess.svg.Arrow(self.move.from_square, self.move.to_square,
                                 color=svg_color)] if self.move else []
        svg = chess.svg.board(self.board, orientation=self.orientation, arrows=arrows,
                              size=480, borders=True,
                              colors={"square light": "#e9e2d2",
                                       "square dark": "#657367",
                                       "margin": "#121c15", "coord": "#94a78f",
                                       "inner border": "#354b39",
                                       "outer border": "#121c15"})
        # Reuse two renderers and stop the prior transition before replacing either SVG.
        # No speculative move is ever pushed onto the tracked board.
        self._finish_transition()
        self.renderer, self._previous_renderer = self._previous_renderer, self.renderer
        self.renderer.load(svg.encode("utf-8"))
        self._render_key = key
        if animate:
            self._has_previous = True
            self._transition_progress = 0.0
            self._transition.start()
        self.update()

    def hideEvent(self, event) -> None:
        self._finish_transition()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowStateChange,
                            QEvent.Type.EnabledChange) and not self._can_animate():
            self._finish_transition()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        surround = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        gradient = QLinearGradient(surround.topLeft(), surround.bottomRight())
        gradient.setColorAt(0.0, QColor("#1f2c22"))
        gradient.setColorAt(0.5, QColor("#152119"))
        gradient.setColorAt(1.0, QColor("#101812"))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor("#354b39"), 1.0))
        painter.drawRoundedRect(surround, 18, 18)

        size = max(1.0, min(self.width(), self.height()) - 20.0)
        board_rect = QRectF((self.width() - size) / 2,
                            (self.height() - size) / 2, size, size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 65))
        painter.drawRoundedRect(board_rect.adjusted(-2, 1, 2, 5), 9, 9)
        clip = QPainterPath()
        clip.addRoundedRect(board_rect, 7, 7)
        painter.setClipPath(clip)
        if self._has_previous:
            self._previous_renderer.render(painter, board_rect)
            painter.setOpacity(self._transition_progress)
        self.renderer.render(painter, board_rect)
        painter.end()


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def cursor_pos_physical() -> tuple[int, int]:
    p = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return int(p.x), int(p.y)


def primary_dpr() -> float:
    scr = QGuiApplication.primaryScreen()
    try:
        return max(1.0, float(scr.devicePixelRatio())) if scr else 1.0
    except Exception:
        return 1.0


def primary_qt_rect() -> QRect:
    scr = QGuiApplication.primaryScreen()
    if scr is None:
        return QRect(0, 0, 1920, 1080)
    return scr.geometry()


def virtual_qt_rect() -> QRect:
    rect = QRect()
    for s in QGuiApplication.screens():
        rect = rect.united(s.geometry())
    if rect.isNull():
        return QRect(0, 0, 1920, 1080)
    return rect


class ArrowOverlay(QWidget):
    """Click-through always-on-top window that paints the engine move and eval."""

    def __init__(self, profile: Profile):
        super().__init__(None)
        self.profile = profile
        self.geometry_helper = BoardGeometry(profile)
        self.dpr = primary_dpr()
        self._move: chess.Move | None = None
        self._score = ""
        self._san = ""
        self._origin = QRectF()
        self._monitors = monitor_rects()
        self.color = QColor("#43e6ac")
        self.line_width = 9
        self.opacity = 85
        self.highlight_squares = True
        self._animations_enabled = True
        self._fade_opacity = 1.0
        self._fade_clock = QElapsedTimer()
        self._fade_easing = QEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_timer = QTimer(self)
        self._fade_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._fade_timer.setSingleShot(True)
        self._fade_timer.setInterval(34)  # At most 30 animation repaints per second.
        self._fade_timer.timeout.connect(self._advance_fade)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._update_geometry()
        self.capture_safe = exclude_from_capture(int(self.winId()))
        self.hide()

    def _update_geometry(self) -> None:
        pts = [physical_to_qt(float(x), float(y), self._monitors)
               for x, y in self.profile.corners]
        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]
        margin = 60
        rect = QRect(int(min(xs)) - margin, int(min(ys)) - margin,
                     int(max(xs) - min(xs)) + margin * 2,
                     int(max(ys) - min(ys)) + margin * 2)
        self._origin = QRectF(rect)
        self.setGeometry(rect)

    def _pt(self, physical: tuple[float, float]) -> QPointF:
        pos = physical_to_qt(*physical, self._monitors)
        return pos - self._origin.topLeft()

    def set_style(self, color: str, width: int, opacity: int, highlights: bool) -> None:
        self.color = QColor(color) if QColor(color).isValid() else QColor("#43e6ac")
        self.line_width = max(3, min(24, int(width)))
        self.opacity = max(25, min(100, int(opacity)))
        self.highlight_squares = bool(highlights)
        self.update()

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)
        if not self._animations_enabled:
            self._finish_fade()

    def _finish_fade(self) -> None:
        self._fade_timer.stop()
        changed = self._fade_opacity != 1.0
        self._fade_opacity = 1.0
        if changed:
            self.update()

    def _advance_fade(self) -> None:
        if self._move is None or not self.isVisible() or not self._animations_enabled:
            self._finish_fade()
            return
        progress = min(1.0, self._fade_clock.elapsed() / 180.0)
        self._fade_opacity = self._fade_easing.valueForProgress(progress)
        if progress < 1.0:
            # Schedule from this frame so a busy event loop cannot bunch up repaints.
            self._fade_timer.start()
        self.update()

    def show_arrow(self, move_uci: str, score: str = "", san: str = "") -> None:
        try:
            move = chess.Move.from_uci(move_uci)
        except Exception:
            return
        if not move or move.from_square == move.to_square:
            self.clear_arrow()
            return
        new_arrow = move != self._move or not self.isVisible()
        changed = new_arrow or score != self._score or san != self._san
        self._move = move
        self._score = score
        self._san = san
        if not changed:
            return
        if new_arrow:
            self._fade_timer.stop()
            self._fade_opacity = 0.0 if self._animations_enabled else 1.0
        self.show()
        if new_arrow:
            self.raise_()
            if self._animations_enabled:
                self._fade_clock.start()
                self._fade_timer.start()
        self.update()

    def clear_arrow(self) -> None:
        self._finish_fade()
        self._move = None
        self.update()
        self.hide()

    def hideEvent(self, event) -> None:
        self._finish_fade()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:
        if self._move is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Painter opacity leaves the native capture-excluded window untouched.
        p.setOpacity(self._fade_opacity)
        p1 = self._pt(self.geometry_helper.center(self._move.from_square))
        p2 = self._pt(self.geometry_helper.center(self._move.to_square))
        color = QColor(self.color)
        color.setAlpha(round(255 * self.opacity / 100))
        adjacent = self._pt(self.geometry_helper.point_to_screen(100, 100))
        zero = self._pt(self.geometry_helper.point_to_screen(0, 100))
        square_size = max(18.0, ((adjacent.x() - zero.x()) ** 2 +
                                 (adjacent.y() - zero.y()) ** 2) ** 0.5)
        width = self.line_width * max(0.6, min(1.8, square_size / 64))
        if self.highlight_squares:
            for square, alpha in ((self._move.from_square, 45), (self._move.to_square, 80)):
                bx, by = self.profile.square_center(square)
                pts = [self._pt(self.geometry_helper.point_to_screen(bx + dx, by + dy))
                       for dx, dy in ((-47, -47), (47, -47), (47, 47), (-47, 47))]
                fill = QColor(self.color)
                fill.setAlpha(alpha)
                p.setPen(QPen(color, 1.5))
                p.setBrush(fill)
                p.drawPolygon(QPolygonF(pts))
        vx, vy = p2.x() - p1.x(), p2.y() - p1.y()
        length = max(1.0, (vx * vx + vy * vy) ** 0.5)
        ux, uy = vx / length, vy / length
        size = min(length * 0.45, max(14.0, square_size * 0.34))
        shaft_end = QPointF(p2.x() - ux * size * 0.65, p2.y() - uy * size * 0.65)
        p.setPen(QPen(QColor(0, 0, 0, 155), width + 4,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(p1, shaft_end)
        p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(p1, shaft_end)
        left = QPointF(p2.x() - ux * size - uy * size * 0.6,
                       p2.y() - uy * size + ux * size * 0.6)
        right = QPointF(p2.x() - ux * size + uy * size * 0.6,
                        p2.y() - uy * size - ux * size * 0.6)
        p.setBrush(color)
        p.setPen(QPen(QColor(0, 0, 0, 155), 1.5))
        p.drawPolygon(QPolygonF([p2, left, right]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color, max(2, width * 0.35)))
        p.drawEllipse(p1, width * 0.7, width * 0.7)

        # eval bubble at board top-left
        text = f"{self._san}  {self._score}".strip()
        if text:
            font = QFont("Segoe UI", 11, QFont.Weight.Bold)
            p.setFont(font)
            metrics = p.fontMetrics()
            text_height = metrics.height()
            credit_font = QFont("Segoe UI")
            credit_font.setPixelSize(10)
            p.setFont(credit_font)
            credit_metrics = p.fontMetrics()
            tw = max(metrics.horizontalAdvance(text), credit_metrics.horizontalAdvance(CREDIT)) + 24
            th = text_height + credit_metrics.height() + 18
            bubble = QRectF(10, 10, tw, th)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(10, 14, 18, 220))
            p.drawRoundedRect(bubble, 8, 8)
            p.setPen(QPen(color))
            p.setFont(font)
            p.drawText(QRectF(10, 16, tw, text_height), Qt.AlignmentFlag.AlignCenter, text)
            p.setFont(credit_font)
            p.setPen(QColor("#a4b7a8"))
            p.drawText(QRectF(10, 20 + text_height, tw, credit_metrics.height()),
                       Qt.AlignmentFlag.AlignCenter, CREDIT)
        p.end()


class CornerPicker(QDialog):
    """Four-click transparent overlay; click coordinates are read through Win32
    so they are physical pixels (same space as mss/pyautogui)."""

    LABELS = ["SOL ÜST", "SAĞ ÜST", "SAĞ ALT", "SOL ALT"]

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setGeometry(primary_qt_rect())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.corners: list[tuple[int, int]] = []
        self._dpr = primary_dpr()
        self._monitors = monitor_rects()
        self.setCursor(Qt.CursorShape.CrossCursor)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.activateWindow()
        self.raise_()
        self.setFocus()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            if self.corners:
                self.corners.pop()
                self.update()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if len(self.corners) >= 4:
            return
        pos = cursor_pos_physical()
        self.corners.append(pos)
        self.update()
        if len(self.corners) == 4:
            QTimer.singleShot(140, lambda: self.accept() if len(self.corners) == 4 else None)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        if event.key() == Qt.Key.Key_Backspace:
            if self.corners:
                self.corners.pop()
                self.update()
            return
        super().keyPressEvent(event)

    def _qt_point(self, physical: tuple[int, int]) -> QPointF:
        geo = self.geometry()
        return physical_to_qt(*physical, self._monitors) - QPointF(geo.x(), geo.y())

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor(4, 8, 12, 135))

        step = min(len(self.corners), 3)
        title = (localize(f"{len(self.corners) + 1}/4 — Tahtanın {self.LABELS[step]} köşesine tıkla")
                 if len(self.corners) < 4 else localize("Kalibrasyon alınıyor..."))
        font = QFont("Segoe UI", 15, QFont.Weight.Bold)
        p.setFont(font)
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(title) + 48
        th = metrics.height() + 26
        box = QRectF((self.width() - tw) / 2, 28, tw, th)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(8, 12, 18, 230))
        p.drawRoundedRect(box, 10, 10)
        p.setPen(QPen(QColor(0, 245, 150)))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, title)
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor(230, 238, 244))
        p.drawText(QRectF(0, box.bottom() + 10, self.width(), 24),
                   Qt.AlignmentFlag.AlignCenter,
                   tr("Sağ tık / Backspace: son köşeyi geri al     ·     Esc: iptal"))
        p.drawText(QRectF(0, box.bottom() + 36, self.width(), 24),
                   Qt.AlignmentFlag.AlignCenter, CREDIT)

        pts = [self._qt_point(c) for c in self.corners]
        if len(pts) >= 2:
            p.setPen(QPen(QColor(0, 245, 150, 220), 3))
            for i in range(len(pts) - 1):
                p.drawLine(pts[i], pts[i + 1])
        for i, pt in enumerate(pts):
            p.setPen(QPen(QColor(0, 245, 150), 2))
            p.setBrush(QColor(8, 12, 18, 230))
            p.drawEllipse(pt, 13, 13)
            p.setPen(QPen(QColor(255, 255, 255)))
            p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            p.drawText(QRectF(pt.x() - 13, pt.y() - 13, 26, 26),
                       Qt.AlignmentFlag.AlignCenter, str(i + 1))
        p.end()


class EngineProvisioner(QThread):
    sig_log = pyqtSignal(str)
    sig_done = pyqtSignal(str)
    sig_fail = pyqtSignal(str)

    def run(self) -> None:
        try:
            local = find_local_engine(ENGINES_DIR)
            if self.isInterruptionRequested():
                return
            if local and probe_engine(local):
                self.sig_done.emit(str(local))
                return
            path = download_latest_stockfish(ENGINES_DIR, log=self.sig_log.emit,
                                             cancelled=self.isInterruptionRequested)
            self.sig_done.emit(str(path))
        except Exception as e:
            self.sig_fail.emit(str(e))


class HotkeyBridge(QObject):
    toggle = pyqtSignal()
    stop = pyqtSignal()


def start_hotkeys(bridge: HotkeyBridge):
    try:
        from pynput import keyboard

        listener = keyboard.GlobalHotKeys({
            "<f8>": lambda: bridge.toggle.emit(),
            "<f10>": lambda: bridge.stop.emit(),
        })
        listener.daemon = True
        listener.start()
        return listener
    except Exception:
        return None
