# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chess
import cv2
import numpy as np

from .boardutil import (
    KEY_TO_CHAR,
    char_for_piece,
    key_for_piece,
    placement_diff,
    placement_is_plausible,
    placement_to_fen,
    start_placement,
)
from .config import profile_dir

BOARD_PX = 800
SQ_PX = BOARD_PX // 8
FEAT_PX = 48
INNER_MARGIN = 0.15
COLOR_WEIGHT = 0.025


def _features(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    m = int(min(h, w) * INNER_MARGIN)
    roi = bgr[m:h - m, m:w - m]
    roi = cv2.resize(roi, (FEAT_PX, FEAT_PX), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    g = gray - float(gray.mean())
    g /= float(g.std()) + 1e-6
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    mag -= float(mag.mean())
    mag /= float(mag.std()) + 1e-6
    return np.concatenate([g.ravel(), (0.6 * mag).ravel()]).astype(np.float32)


def _color(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    y0, y1 = int(h * 0.28), int(h * 0.72)
    x0, x1 = int(w * 0.28), int(w * 0.72)
    roi = bgr[y0:y1, x0:x1]
    return roi.reshape(-1, 3).mean(axis=0).astype(np.float32)


@dataclass
class Template:
    key: str
    parity: bool
    raw: np.ndarray


@dataclass
class BoardRead:
    keys: list[list[str]]
    chars: list[list[str | None]]
    conf: np.ndarray
    valid: bool
    note: str

    @property
    def mean_conf(self) -> float:
        return float(self.conf.mean())

    def placement(self) -> list[list[str | None]]:
        return self.chars

    def fen(self, turn: str = "w") -> str:
        return placement_to_fen(self.chars, turn)


@dataclass(frozen=True)
class OrientationDetection:
    """Physical colour nearest the screen bottom; None means no safe inference."""

    color: str | None
    confidence: float
    reason: str


def rotate_read(read: BoardRead) -> BoardRead:
    """Rotate coordinates 180 degrees without changing labels or the source read.

    Use once after changing a profile's runtime orientation to reuse the frame
    already classified under its previous orientation.
    """
    keys = [row[::-1] for row in read.keys[::-1]]
    chars = [row[::-1] for row in read.chars[::-1]]
    conf = np.flip(np.asarray(read.conf), axis=(0, 1)).copy()
    valid, note = placement_is_plausible(chars)
    return BoardRead(keys, chars, conf, valid, note)


@lru_cache(maxsize=1)
def _opening_placements() -> frozenset[str]:
    """Exact positions through two legal opening plies, independent of turn."""
    board = chess.Board()
    placements = {board.board_fen()}
    for move in list(board.legal_moves):
        board.push(move)
        placements.add(board.board_fen())
        for reply in list(board.legal_moves):
            board.push(reply)
            placements.add(board.board_fen())
            board.pop()
        board.pop()
    return frozenset(placements)


def _foreground(crop: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Estimate a sprite silhouette and its brightness before template labelling.

    Corner samples model the local square's background and gradual lighting.
    Filling its foreground outline also handles white sprites nearly as bright
    as a light square. Erosion removes contrasting outlines and small shadows
    from the brightness measurement.
    """
    crop = cv2.resize(crop, (100, 100), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    centers = ((10, 10), (89, 10), (10, 89), (89, 89))
    samples = [crop[y - 5:y + 6, x - 5:x + 6].reshape(-1, 3) for x, y in centers]
    colors = np.array([np.median(sample, axis=0) for sample in samples])
    basis = np.array([[1, x, y] for x, y in centers], dtype=np.float32)
    model = np.linalg.lstsq(basis, colors, rcond=None)[0]
    yy, xx = np.mgrid[:100, :100]
    background = model[0] + xx[..., None] * model[1] + yy[..., None] * model[2]
    noise = float(np.median(np.concatenate([
        np.abs(sample - color).ravel() for sample, color in zip(samples, colors)
    ])))
    difference = np.max(np.abs(crop.astype(np.float32) - background), axis=2)
    mask = np.uint8(difference > max(14.0, 6.0 * noise)) * 255
    mask[:8] = mask[-8:] = 0
    mask[:, :8] = mask[:, -8:] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    silhouette = np.zeros((100, 100), np.uint8)
    if not contours:
        return silhouette, 0.0, 0.0
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < 70:
        return silhouette, 0.0, 0.0
    cv2.drawContours(silhouette, [contour], -1, 255, cv2.FILLED)
    core = cv2.erode(silhouette, np.ones((3, 3), np.uint8), iterations=2) > 0
    if int(core.sum()) < 40:
        return np.zeros_like(silhouette), 0.0, 0.0
    bg_gray = background @ np.array([0.114, 0.587, 0.299])
    brightness = float(np.median(gray[core]))
    contrast = float(np.median(gray[core] - bg_gray[core]))
    return silhouette, brightness, contrast


def _silhouette_similarity(first: np.ndarray, second: np.ndarray) -> float:
    def centered(mask):
        moments = cv2.moments(mask)
        if not moments["m00"]:
            return mask
        dx = 49.5 - moments["m10"] / moments["m00"]
        dy = 49.5 - moments["m01"] / moments["m00"]
        return cv2.warpAffine(mask, np.float32([[1, 0, dx], [0, 1, dy]]),
                              (100, 100), flags=cv2.INTER_NEAREST) > 0

    first = centered(first)
    scores = []
    for mask in (second, cv2.rotate(second, cv2.ROTATE_180)):
        mask = centered(mask)
        union = int((first | mask).sum())
        scores.append(float((first & mask).sum()) / max(1, union))
    return max(scores)


def _initial_orientation(warped: np.ndarray) -> OrientationDetection:
    """Require a complete initial layout before assigning any piece labels."""
    masks = [[None] * 8 for _ in range(8)]
    brightness = np.zeros((8, 8))
    contrast = np.zeros((8, 8))
    for row in range(8):
        for col in range(8):
            crop = warped[row * SQ_PX:(row + 1) * SQ_PX,
                          col * SQ_PX:(col + 1) * SQ_PX]
            mask, brightness[row, col], contrast[row, col] = _foreground(crop)
            masks[row][col] = mask
            area = float(np.count_nonzero(mask)) / mask.size
            occupied = row in (0, 1, 6, 7)
            if (occupied and not 0.035 <= area <= 0.65) or (not occupied and area > 0.015):
                return OrientationDetection(None, 0.0, "initial occupancy is incomplete or pieces have moved")

    # Eight repeated pawns, paired rooks/knights/bishops, and corresponding
    # silhouettes on the opposing back rank rule out ordinary non-start boards.
    for row in (1, 6):
        if any(_silhouette_similarity(masks[row][0], masks[row][col]) < 0.70
               for col in range(1, 8)):
            return OrientationDetection(None, 0.0, "initial pawn row is inconsistent")
    for row in (0, 7):
        if any(_silhouette_similarity(masks[row][col], masks[row][7 - col]) < 0.65
               for col in (0, 1, 2)):
            return OrientationDetection(None, 0.0, "initial back rank is inconsistent")
        representatives = [masks[row][col] for col in range(5)]
        representatives.append(masks[1 if row == 0 else 6][0])
        if any(_silhouette_similarity(first, second) > 0.96
               for index, first in enumerate(representatives)
               for second in representatives[index + 1:]):
            return OrientationDetection(None, 0.0, "initial piece silhouettes are not distinguishable")
    if any(_silhouette_similarity(masks[0][col], masks[7][col]) < 0.60
           for col in range(8)):
        return OrientationDetection(None, 0.0, "opposing initial back ranks disagree")

    top = brightness[:2].ravel()
    bottom = brightness[6:].ravel()
    gap = float(np.median(bottom) - np.median(top))
    relative_gap = float(np.median(contrast[6:]) - np.median(contrast[:2]))
    bright, dark = (bottom, top) if gap > 0 else (top, bottom)
    separation = float(np.percentile(bright, 15) - np.percentile(dark, 85))
    if abs(gap) < 45 or separation < 25 or gap * relative_gap <= 0 or abs(relative_gap) < 35:
        return OrientationDetection(None, 0.0, "foreground piece colours are ambiguous against the square backgrounds")
    color = "white" if gap > 0 else "black"
    return OrientationDetection(color, min(0.99, 0.90 + separation / 2000),
                                "complete initial layout with separated foreground brightness")


def _shift(bgr: np.ndarray, dx: int, dy: int) -> np.ndarray:
    if dx == 0 and dy == 0:
        return bgr
    h, w = bgr.shape[:2]
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(bgr, M, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT)


class SquareClassifier:
    def __init__(self, pieces: list[Template], empties: list[Template]):
        self.pieces = pieces
        self.empties = empties
        # Translation-tolerant piece bank: a view flip puts the same upright
        # sprite on a different square. Independent two-pixel centering offsets
        # can differ by four pixels, while empty square textures stay static.
        all_t: list[Template] = []
        for t in pieces:
            for dx, dy in ((0, 0), (2, 0), (-2, 0), (0, 2), (0, -2),
                           (2, 2), (-2, -2), (2, -2), (-2, 2),
                           (4, 0), (-4, 0), (0, 4), (0, -4),
                           (4, 4), (-4, -4), (4, -4), (-4, 4)):
                all_t.append(Template(t.key, t.parity, _shift(t.raw, dx, dy)))
        all_t.extend(empties)
        if not all_t:
            raise ValueError("Şablon seti boş.")
        self.keys = [t.key for t in all_t]
        self.key_arr = np.array(self.keys)
        self.is_empty = self.key_arr == "empty"
        self.parities = np.array([t.parity for t in all_t], dtype=bool)
        self.feats = np.stack([_features(t.raw) for t in all_t]).astype(np.float32)
        self.fnorm = (self.feats * self.feats).sum(axis=1)
        self.colors = np.stack([_color(t.raw) for t in all_t]).astype(np.float32)
        self.dim = self.feats.shape[1]
        self.bg: dict[bool, np.ndarray] = {}
        for parity in (True, False):
            arr = [_color(t.raw) for t in empties if t.parity == parity]
            self.bg[parity] = np.mean(arr, axis=0) if arr else np.zeros(3, np.float32)
        self.bg_shift = np.stack([self.bg[bool(p)] for p in self.parities])

    def classify(self, crop_bgr: np.ndarray, parity: bool) -> tuple[str, float, float]:
        f = _features(crop_bgr)
        d = (self.fnorm - 2.0 * (self.feats @ f) + float(f @ f)) / self.dim
        d = np.maximum(d, 0.0)
        # Piece colours are compared after shifting the square to the template's background parity.
        color = _color(crop_bgr)
        adj = self.colors + (self.bg[parity] - self.bg_shift)
        cd = np.mean((adj - color) ** 2, axis=1) / (255.0 ** 2)
        scores = d + COLOR_WEIGHT * cd
        scores[self.is_empty & (self.parities != parity)] += 10.0

        idx = int(np.argmin(scores))
        best_key = self.keys[idx]
        same_class = self.key_arr == best_key
        if bool((~same_class).any()):
            second = float(np.min(scores[~same_class]))
        else:
            second = float(scores[idx]) + 1.0
        best = float(scores[idx])
        conf = max(0.0, min(1.0, (second - best) / max(second, 1e-6)))
        return best_key, conf, best


class Profile:
    """Calibrated board geometry + piece templates. Loaded once per worker start."""

    def __init__(self, data: dict, root: Path):
        self.data = data
        self.root = root
        self.name = str(data.get("name", root.name))
        self.corners = np.float32(data["corners"])
        self.color_at_bottom = str(data.get("color_at_bottom", "white"))
        if self.color_at_bottom not in ("white", "black"):
            self.color_at_bottom = "white"
        self.board_px = int(data.get("board_px", BOARD_PX))
        if self.board_px != BOARD_PX:
            raise ValueError("Sadece 800px kalibrasyon profilleri destekleniyor.")
        self.created = data.get("created", "")

        pieces: list[Template] = []
        empties: list[Template] = []
        for t in data.get("templates", []):
            img_path = root / t["image"]
            raw = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
            if raw is None:
                continue
            tpl = Template(key=t["key"], parity=bool(t["parity"]), raw=raw)
            (empties if tpl.key == "empty" else pieces).append(tpl)
        self.classifier = SquareClassifier(pieces, empties)

        xs = self.corners[:, 0]
        ys = self.corners[:, 1]
        pad = 8
        self.bbox = (int(xs.min()) - pad, int(ys.min()) - pad,
                     int(xs.max()) + pad, int(ys.max()) + pad)
        self._dst = np.float32([[0, 0], [BOARD_PX, 0], [BOARD_PX, BOARD_PX], [0, BOARD_PX]])
        self._M = cv2.getPerspectiveTransform(self.corners, self._dst)

    def set_orientation(self, color: str) -> None:
        """Change runtime coordinate mapping only; calibration files stay intact."""
        if color not in ("white", "black"):
            raise ValueError("color_at_bottom white/black olmalı")
        self.color_at_bottom = color

    # ---- geometry -----------------------------------------------------
    def warp(self, screen_bgr: np.ndarray, origin: tuple[int, int] = (0, 0)) -> np.ndarray:
        if origin != (0, 0):
            src = self.corners - np.float32([[origin[0], origin[1]]])
            M = cv2.getPerspectiveTransform(src, self._dst)
        else:
            M = self._M
        return cv2.warpPerspective(screen_bgr, M, (BOARD_PX, BOARD_PX),
                                   flags=cv2.INTER_LINEAR)

    def square_center(self, square: chess.Square) -> tuple[float, float]:
        f = chess.square_file(square)
        r = chess.square_rank(square)
        if self.color_at_bottom == "white":
            sr, sc = 7 - r, f
        else:
            sr, sc = r, 7 - f
        x = (sc + 0.5) * SQ_PX
        y = (sr + 0.5) * SQ_PX
        return x, y

    # ---- reading ------------------------------------------------------
    def read_image(self, screen_bgr: np.ndarray, origin: tuple[int, int] = (0, 0)) -> BoardRead:
        return self.read_warped(self.warp(screen_bgr, origin))

    def read_warped(self, warped: np.ndarray) -> BoardRead:
        keys = [["empty"] * 8 for _ in range(8)]
        chars: list[list[str | None]] = [[None] * 8 for _ in range(8)]
        conf = np.zeros((8, 8), dtype=np.float32)
        for sr in range(8):
            for sc in range(8):
                crop = warped[sr * SQ_PX:(sr + 1) * SQ_PX, sc * SQ_PX:(sc + 1) * SQ_PX]
                if self.color_at_bottom == "white":
                    r, c = sr, sc
                    sq = chess.square(sc, 7 - sr)
                else:
                    r, c = 7 - sr, 7 - sc
                    sq = chess.square(7 - sc, sr)
                key, cfd, _ = self.classifier.classify(
                    crop, (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1)
                keys[r][c] = key
                chars[r][c] = KEY_TO_CHAR.get(key)
                conf[r][c] = cfd
        valid, note = placement_is_plausible(chars)
        return BoardRead(keys=keys, chars=chars, conf=conf, valid=valid, note=note)

    def detect_orientation(self, warped: np.ndarray,
                           read: BoardRead | None = None) -> OrientationDetection:
        """Infer the physical bottom colour without mutating the profile.

        A supplied read is canonical under the *current* runtime orientation.
        Its screen coordinates are reconstructed without classifying squares
        again. The caller owns any policy for retaining a tracked game's view.
        """
        if read is None:
            read = self.read_warped(warped)
        plausible, note = placement_is_plausible(read.chars)
        if not read.valid or not plausible:
            return OrientationDetection(None, 0.0, "invalid board read: " + (note or read.note))
        conf = np.asarray(read.conf, dtype=np.float32)
        if conf.shape != (8, 8) or not np.isfinite(conf).all() or np.any((conf < 0) | (conf > 1)):
            return OrientationDetection(None, 0.0, "invalid square confidence")
        occupied = np.array([[piece is not None for piece in row] for row in read.chars])
        if (float(conf.mean()) < 0.20 or float(np.percentile(conf, 10)) < 0.08 or
                float(conf[occupied].min()) < 0.08):
            return OrientationDetection(None, 0.0, "low confidence board read")

        # Screen rows always run top-to-bottom. Reversing this transform yields
        # the two candidate canonical placements without swapping piece colours.
        screen = read if self.color_at_bottom == "white" else rotate_read(read)
        candidates = (("white", screen), ("black", rotate_read(screen)))
        for color, candidate in candidates:
            if candidate.chars == start_placement():
                return OrientationDetection(color, 0.95 + 0.04 * read.mean_conf,
                                            "exact initial arrangement")
        for color, candidate in candidates:
            if candidate.fen().split()[0] in _opening_placements():
                return OrientationDetection(color, 0.92 + 0.04 * read.mean_conf,
                                            "exact legal opening arrangement")

        supported = []
        for color, candidate in candidates:
            white = [(r, c) for r in range(8) for c in range(8)
                     if candidate.chars[r][c] is not None and candidate.chars[r][c].isupper()]
            black = [(r, c) for r in range(8) for c in range(8)
                     if candidate.chars[r][c] is not None and candidate.chars[r][c].islower()]
            wp = [r for r, c in white if candidate.chars[r][c] == "P"]
            bp = [r for r, c in black if candidate.chars[r][c] == "p"]
            if len(white) + len(black) < 20 or min(len(white), len(black)) < 8 or min(len(wp), len(bp)) < 4:
                continue
            wk = next((r, c) for r, c in white if candidate.chars[r][c] == "K")
            bk = next((r, c) for r, c in black if candidate.chars[r][c] == "k")
            if wk[0] < 5 or bk[0] > 2 or min(candidate.conf[wk], candidate.conf[bk]) < 0.16:
                continue
            piece_support = min(sum(r >= 4 for r, _ in white) / len(white),
                                sum(r <= 3 for r, _ in black) / len(black))
            pawn_support = min(sum(r >= 4 for r in wp) / len(wp),
                               sum(r <= 3 for r in bp) / len(bp))
            separation = float(np.mean([r for r, _ in white]) - np.mean([r for r, _ in black]))
            pawn_separation = float(np.mean(wp) - np.mean(bp))
            if piece_support < 0.75 or pawn_support < 0.75 or separation < 2.2 or pawn_separation < 1.5:
                continue
            # Counts alone do not catch adjacent kings, excess pawns, or both
            # kings in check. Side-to-move is deliberately not inferred here.
            if not any(chess.Board(candidate.fen(turn)).is_valid() for turn in ("w", "b")):
                continue
            supported.append((color, min(piece_support, pawn_support)))
        if len(supported) == 1:
            color, support = supported[0]
            return OrientationDetection(color, min(0.89, 0.72 + 0.17 * support),
                                        "dense position: opposing home-side kings, pieces and pawns agree")
        return OrientationDetection(None, 0.0, "sparse or ambiguous piece distribution")

    def verify_start(self, warped: np.ndarray) -> dict:
        read = self.read_warped(warped)
        expected = start_placement()
        diff = placement_diff(expected, read.chars)
        return {
            "ok": not diff and read.valid,
            "mismatches": [(r, c, expected[r][c], read.chars[r][c], float(read.conf[r][c])) for r, c in diff],
            "valid": read.valid,
            "note": read.note,
            "mean_conf": read.mean_conf,
        }

    def debug_image(self, warped: np.ndarray, read: BoardRead) -> np.ndarray:
        img = warped.copy()
        for r in range(8):
            for c in range(8):
                key = read.keys[r][c]
                if self.color_at_bottom == "white":
                    sr, sc = r, c
                else:
                    sr, sc = 7 - r, 7 - c
                x, y = sc * SQ_PX, sr * SQ_PX
                label = "-" if key == "empty" else key
                ok = read.conf[r][c] >= 0.08
                cv2.putText(img, f"{label}", (x + 8, y + 30), cv2.FONT_HERSHEY_SIMPLEX,
                            0.8, (0, 220, 0) if ok else (0, 0, 255), 2, cv2.LINE_AA)
                cv2.putText(img, f"{read.conf[r][c]:.2f}", (x + 8, y + 62), cv2.FONT_HERSHEY_SIMPLEX,
                            0.55, (0, 180, 255), 1, cv2.LINE_AA)
        return img


def load_profile(name: str) -> Profile:
    root = profile_dir(name)
    pj = root / "profile.json"
    if not pj.exists():
        raise FileNotFoundError(f"Profil bulunamadı: {name}")
    data = json.loads(pj.read_text("utf-8"))
    return Profile(data, root)


def create_profile(name: str, screen_bgr: np.ndarray, corners: list[list[float]],
                    color_at_bottom: str, log=print,
                    screen_origin: tuple[int, int] = (0, 0)) -> tuple[Profile, dict]:
    """Capture all 64 starting-position squares as templates and save the profile."""
    if color_at_bottom not in ("white", "black", "auto"):
        raise ValueError("color_at_bottom white/black/auto olmalı")
    name = "".join(ch for ch in name.strip() if ch.isalnum() or ch in "-_")
    if not name:
        raise ValueError("Profil adı boş olamaz.")
    corners_np = np.float32(corners)
    if corners_np.shape != (4, 2) or not np.isfinite(corners_np).all():
        raise ValueError("4 köşe gerekli.")
    local_corners = corners_np - np.float32(screen_origin)
    if (not cv2.isContourConvex(local_corners) or
            cv2.contourArea(local_corners, oriented=True) < 4096):
        raise ValueError("Köşeleri sol üst → sağ üst → sağ alt → sol alt sırasıyla seç.")
    h, w = screen_bgr.shape[:2]
    if (local_corners[:, 0].min() < 0 or local_corners[:, 1].min() < 0 or
            local_corners[:, 0].max() > w or local_corners[:, 1].max() > h):
        raise ValueError("Seçilen köşeler ekran görüntüsünün dışında.")
    dst = np.float32([[0, 0], [BOARD_PX, 0], [BOARD_PX, BOARD_PX], [0, BOARD_PX]])
    M = cv2.getPerspectiveTransform(local_corners, dst)
    warped = cv2.warpPerspective(screen_bgr, M, (BOARD_PX, BOARD_PX), flags=cv2.INTER_LINEAR)

    if color_at_bottom == "auto":
        orientation = _initial_orientation(warped)
        if orientation.color is None:
            raise ValueError("Otomatik yön için net bir başlangıç dizilimi gerekli: " + orientation.reason)
        color_at_bottom = orientation.color
        log(f"Alttaki taş rengi otomatik algılandı: {color_at_bottom}")

    root = profile_dir(name)
    pieces_dir = root / "pieces"
    pieces_dir.mkdir(parents=True, exist_ok=True)
    for old in pieces_dir.glob("*.png"):
        old.unlink()

    expected = chess.Board()
    templates_meta: list[dict] = []
    counters: dict[str, int] = {}
    pieces: list[Template] = []
    empties: list[Template] = []
    log("Başlangıç diziliminden taş şablonları çıkarılıyor...")
    for sr in range(8):
        for sc in range(8):
            if color_at_bottom == "white":
                sq = chess.square(sc, 7 - sr)
            else:
                sq = chess.square(7 - sc, sr)
            piece = expected.piece_at(sq)
            key = "empty" if piece is None else key_for_piece(piece)
            parity = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            crop = warped[sr * SQ_PX:(sr + 1) * SQ_PX, sc * SQ_PX:(sc + 1) * SQ_PX].copy()
            if crop.size == 0:
                raise RuntimeError("Kalibrasyon görüntüsü tahta alanını kapsamıyor.")
            idx = counters.get(key, 0)
            counters[key] = idx + 1
            rel = f"pieces/{key}_{idx:02d}.png"
            cv2.imwrite(str(root / rel), crop)
            meta = {"key": key, "parity": bool(parity), "image": rel,
                    "screen_row": sr, "screen_col": sc,
                    "chess_square": chess.square_name(sq)}
            templates_meta.append(meta)
            tpl = Template(key=key, parity=bool(parity), raw=crop)
            (empties if key == "empty" else pieces).append(tpl)

    data = {
        "name": name,
        "version": 1,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "color_at_bottom": color_at_bottom,
        "corners": [[float(x), float(y)] for x, y in corners_np],
        "board_px": BOARD_PX,
        "square_px": SQ_PX,
        "templates": templates_meta,
    }
    (root / "profile.json").write_text(json.dumps(data, indent=2), "utf-8")
    cv2.imwrite(str(root / "preview.png"), warped)

    prof = load_profile(name)
    report = prof.verify_start(warped)
    log(f"Profil yazıldı: {root} — doğrulama: {'OK' if report['ok'] else 'HATA'}")
    return prof, report


class ScreenGrabber:
    """mss handle must live in the thread that grabs. Construct inside the worker."""

    def __init__(self, bbox: tuple[int, int, int, int] | None = None):
        import mss
        self._mss = (getattr(mss, "MSS", None) or mss.mss)()
        self.bbox = bbox
        self.origin = (bbox[0], bbox[1]) if bbox else (0, 0)

    def grab(self) -> np.ndarray:
        if self.bbox is None:
            mon = self._mss.monitors[0]
            self.origin = (int(mon["left"]), int(mon["top"]))
        else:
            x1, y1, x2, y2 = self.bbox
            mon = {"left": int(x1), "top": int(y1),
                   "width": max(1, int(x2 - x1)), "height": max(1, int(y2 - y1))}
            self.origin = (int(x1), int(y1))
        shot = self._mss.grab(mon)
        return np.asarray(shot, dtype=np.uint8)[:, :, :3].copy()

    def close(self) -> None:
        try:
            self._mss.close()
        except Exception:
            pass
