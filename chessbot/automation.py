# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import ctypes
import random
import time
from typing import Callable

import chess
import cv2
import numpy as np

SQ = 100


def set_dpi_awareness() -> None:
    """DPI setup for standalone capture tools; the GUI lets QApplication own it."""
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        set_context = user32.SetProcessDpiAwarenessContext
        set_context.argtypes = [ctypes.c_void_p]
        set_context.restype = ctypes.c_int
        if set_context(ctypes.c_void_p(-4)) or ctypes.get_last_error() == 5:
            return  # V2, or awareness already owned by the host process.
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass


class AutomationAbort(RuntimeError):
    pass


class BoardGeometry:
    """Profile homography in reverse: warped board pixels -> screen pixels."""

    def __init__(self, profile):
        self.profile = profile
        self._minv = np.linalg.inv(profile._M)

    def point_to_screen(self, x: float, y: float) -> tuple[float, float]:
        pt = np.array([[[x, y]]], dtype=np.float32)
        out = cv2.perspectiveTransform(pt, self._minv)[0, 0]
        return float(out[0]), float(out[1])

    def screen_corners(self) -> np.ndarray:
        return self.profile.corners

    def center(self, square: chess.Square, rng: random.Random | None = None,
               jitter: float = 9.0) -> tuple[float, float]:
        f = chess.square_file(square)
        r = chess.square_rank(square)
        if self.profile.color_at_bottom == "white":
            sr, sc = 7 - r, f
        else:
            sr, sc = r, 7 - f
        x = (sc + 0.5) * SQ
        y = (sr + 0.5) * SQ
        if rng is not None and jitter > 0:
            x += rng.uniform(-jitter, jitter)
            y += rng.uniform(-jitter, jitter)
        return self.point_to_screen(x, y)


class MousePlayer:
    def __init__(self, humanize: bool = True,
                 stop_requested: Callable[[], bool] | None = None):
        import pyautogui

        self.pyautogui = pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.02
        self.humanize = humanize
        self.rng = random.Random()
        self._should_stop = stop_requested or (lambda: False)

    def _sleep(self, seconds: float) -> bool:
        end = time.monotonic() + max(0.0, seconds)
        while not self._should_stop():
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(0.02, remaining))
        return False

    def _release_button(self) -> None:
        # PyAutoGUI's corner failsafe must not prevent releasing a held button.
        pa = self.pyautogui
        failsafe = pa.FAILSAFE
        try:
            pa.FAILSAFE = False
            pa.mouseUp()
        finally:
            pa.FAILSAFE = failsafe

    def _bezier(self, p1, p2, ctrl, t):
        u = 1.0 - t
        x = u * u * p1[0] + 2 * u * t * ctrl[0] + t * t * p2[0]
        y = u * u * p1[1] + 2 * u * t * ctrl[1] + t * t * p2[1]
        return x, y

    def click(self, x: float, y: float) -> None:
        pa = self.pyautogui
        if self._should_stop():
            return
        try:
            pa.moveTo(x, y, duration=0.06)
            if not self._should_stop():
                pa.click()
        except pa.FailSafeException as e:
            raise AutomationAbort("Fare sol-üst köşeye gitti; otomasyon durduruldu.") from e

    def play_clicks(self, move: chess.Move, geom: BoardGeometry,
                    delay_range: tuple[float, float] = (0.10, 0.22)) -> None:
        """Click-source / click-target fallback for boards with drag disabled."""
        rng = self.rng
        if not self._sleep(rng.uniform(float(delay_range[0]), float(delay_range[1]))):
            return
        p1 = geom.center(move.from_square, rng if self.humanize else None, jitter=6.0)
        p2 = geom.center(move.to_square, rng if self.humanize else None, jitter=5.0)
        self.click(p1[0], p1[1])
        if not self._sleep(rng.uniform(0.12, 0.24)):
            return
        self.click(p2[0], p2[1])
        self._sleep(rng.uniform(0.08, 0.16))

    def play(self, move: chess.Move, geom: BoardGeometry,
             delay_range: tuple[float, float] = (0.35, 1.1)) -> None:
        pa = self.pyautogui
        rng = self.rng
        if not self._sleep(rng.uniform(float(delay_range[0]), float(delay_range[1]))):
            return
        p1 = geom.center(move.from_square, rng if self.humanize else None)
        p2 = geom.center(move.to_square, rng if self.humanize else None, jitter=6.0)
        button_down = False
        try:
            pa.moveTo(p1[0], p1[1], duration=rng.uniform(0.06, 0.16))
            if not self._sleep(rng.uniform(0.03, 0.08)):
                return
            button_down = True
            pa.mouseDown()
            n = rng.randint(6, 10) if self.humanize else 1
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            length = max(1.0, (dx * dx + dy * dy) ** 0.5)
            ox, oy = -dy / length, dx / length
            bend = rng.uniform(-0.10, 0.10) * length if self.humanize else 0.0
            ctrl = ((p1[0] + p2[0]) / 2 + ox * bend, (p1[1] + p2[1]) / 2 + oy * bend)
            for i in range(1, n + 1):
                if self._should_stop():
                    return
                t = i / n
                if self.humanize:
                    t = t * t * (3 - 2 * t)  # ease-in-out
                px, py = self._bezier(p1, p2, ctrl, t)
                pa.moveTo(px, py, duration=rng.uniform(0.012, 0.04))
        except pa.FailSafeException as e:
            raise AutomationAbort("Fare sol-üst köşeye gitti; otomasyon durduruldu.") from e
        finally:
            if button_down:
                self._release_button()
        self._sleep(rng.uniform(0.08, 0.18))


def _sobel(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    mag = cv2.GaussianBlur(mag, (3, 3), 0)
    mag -= float(mag.min())
    top = float(mag.max())
    if top > 1e-6:
        mag = mag * (255.0 / top)
    return mag.astype(np.float32)


def find_promotion_piece(profile, warped: np.ndarray, move: chess.Move,
                         color: chess.Color, piece: str = "q",
                         min_score: float = 0.42) -> tuple[float, float, float] | None:
    """Best-effort location of a promotion button in chess.com's promotion picker.

    Returns warped-board coordinates + NCC score, or None. The picker is inside
    the board near the destination file; we match the promoted piece sprite on
    Sobel magnitude so the panel background does not matter.
    """
    dst = move.to_square
    df = chess.square_file(dst)
    dr = chess.square_rank(dst)
    if profile.color_at_bottom == "white":
        sr, sc = 7 - dr, df
        inward = 1 if sr <= 0 else -1
    else:
        sr, sc = dr, 7 - df
        inward = -1 if sr >= 7 else 1
    c0 = max(0, (sc - 1) * SQ)
    c1 = min(800, (sc + 2) * SQ)
    rows = [(sr + inward * i) for i in range(0, 5)]
    rows = [r for r in rows if 0 <= r <= 7]
    if not rows:
        return None
    r0 = min(rows) * SQ
    r1 = (max(rows) + 1) * SQ
    region = warped[r0:r1, c0:c1]
    if region.size == 0:
        return None
    region_edges = _sobel(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY))

    key = ("w" if color == chess.WHITE else "b") + piece.lower()
    templates = [t for t in profile.classifier.pieces if t.key == key]
    if not templates:
        return None

    best: tuple[float, float, float] | None = None
    for tpl in templates:
        for scale in (0.80, 0.95, 1.10, 1.25, 1.40, 1.60, 1.90):
            size = max(24, int(tpl.raw.shape[0] * scale))
            img = cv2.resize(tpl.raw, (size, size), interpolation=cv2.INTER_AREA)
            edges = _sobel(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
            if edges.shape[0] >= region_edges.shape[0] or edges.shape[1] >= region_edges.shape[1]:
                continue
            res = cv2.matchTemplate(region_edges, edges, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if best is None or mx > best[2]:
                bx = c0 + loc[0] + edges.shape[1] / 2
                by = r0 + loc[1] + edges.shape[0] / 2
                best = (float(bx), float(by), float(mx))
    if best and best[2] >= min_score:
        return best
    return None


def find_promotion_queen(profile, warped: np.ndarray, move: chess.Move,
                         color: chess.Color) -> tuple[float, float, float] | None:
    return find_promotion_piece(profile, warped, move, color, "q")
