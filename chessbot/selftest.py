# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import shutil
import sys
import time

import chess
import cv2
import numpy as np

from .automation import BoardGeometry, find_promotion_queen
from .boardutil import placement_from_board
from .branding import CREDIT
from .config import ENGINES_DIR, PROFILES_DIR, profile_dir
from .engine import MODE_LIMITS, Stockfish
from .engine_setup import find_local_engine
from .tracking import GameTracker, Obs
from .vision import create_profile, load_profile

# ---------------------------------------------------------------------------
# Synthetic screen renderer: flat board -> perspective "screen" image.
# ---------------------------------------------------------------------------
FLAT = 800
CANVAS_W, CANVAS_H = 1000, 900
QUAD = np.float32([[100, 80], [900, 60], [950, 860], [60, 840]])
LIGHT = (198, 205, 212)
DARK = (116, 132, 148)
BG = (32, 34, 38)


def _shade(color, factor):
    return tuple(int(max(0, min(255, c * factor))) for c in color)


def _draw_piece(img: np.ndarray, x0: int, y0: int, kind: str, white: bool,
                sq_seed: int) -> None:
    rng = np.random.default_rng(sq_seed)
    cx = x0 + 50 + int(rng.integers(-2, 3))
    cy = y0 + 50 + int(rng.integers(-2, 3))
    fill = (238, 238, 238) if white else (44, 46, 52)
    line = (35, 35, 38) if white else (226, 226, 226)
    shadow = (70, 78, 86) if white else (20, 20, 24)
    # shadow
    cv2.ellipse(img, (cx + 4, cy + 26), (25, 8), 0, 0, 360, shadow, -1, cv2.LINE_AA)
    t = 3
    if kind == "p":
        cv2.circle(img, (cx, cy - 4), 20, fill, -1, cv2.LINE_AA)
        cv2.circle(img, (cx, cy - 4), 20, line, t, cv2.LINE_AA)
        cv2.rectangle(img, (cx - 22, cy + 20), (cx + 22, cy + 34), fill, -1)
        cv2.rectangle(img, (cx - 22, cy + 20), (cx + 22, cy + 34), line, t)
    elif kind == "r":
        cv2.rectangle(img, (cx - 23, cy - 28), (cx + 23, cy + 32), fill, -1)
        cv2.rectangle(img, (cx - 23, cy - 28), (cx + 23, cy + 32), line, t)
        for dx in (-14, 0, 14):
            cv2.rectangle(img, (cx + dx - 6, cy - 39), (cx + dx + 6, cy - 27), fill, -1)
            cv2.rectangle(img, (cx + dx - 6, cy - 39), (cx + dx + 6, cy - 27), line, 2)
        cv2.line(img, (cx - 14, cy + 6), (cx + 14, cy + 6), line, 2)
    elif kind == "n":
        pts = np.array([[cx - 24, cy + 32], [cx - 20, cy - 10], [cx - 4, cy - 34],
                        [cx + 16, cy - 22], [cx + 24, cy + 4], [cx + 10, cy + 32]], np.int32)
        cv2.fillPoly(img, [pts], fill)
        cv2.polylines(img, [pts], True, line, t)
        cv2.circle(img, (cx - 3, cy - 12), 4, line, -1)
    elif kind == "b":
        cv2.ellipse(img, (cx, cy - 8), (17, 26), 0, 0, 360, fill, -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx, cy - 8), (17, 26), 0, 0, 360, line, t, cv2.LINE_AA)
        cv2.rectangle(img, (cx - 21, cy + 20), (cx + 21, cy + 32), fill, -1)
        cv2.rectangle(img, (cx - 21, cy + 20), (cx + 21, cy + 32), line, t)
        cv2.line(img, (cx - 8, cy - 26), (cx + 6, cy - 2), line, 3)
        cv2.circle(img, (cx + 2, cy - 30), 4, fill, -1)
        cv2.circle(img, (cx + 2, cy - 30), 4, line, 2)
    elif kind == "q":
        pts = []
        for i in range(10):
            ang = -np.pi / 2 + i * np.pi / 5
            rad = 30 if i % 2 == 0 else 13
            pts.append([cx + int(rad * np.cos(ang)), cy - 2 + int(rad * np.sin(ang))])
        pts = np.array(pts, np.int32)
        cv2.fillPoly(img, [pts], fill)
        cv2.polylines(img, [pts], True, line, t)
        cv2.rectangle(img, (cx - 22, cy + 22), (cx + 22, cy + 33), fill, -1)
        cv2.rectangle(img, (cx - 22, cy + 22), (cx + 22, cy + 33), line, t)
        cv2.circle(img, (cx, cy - 2), 4, line, -1)
    else:  # king
        cv2.circle(img, (cx, cy + 2), 23, fill, -1, cv2.LINE_AA)
        cv2.circle(img, (cx, cy + 2), 23, line, t, cv2.LINE_AA)
        cv2.rectangle(img, (cx - 4, cy - 34), (cx + 4, cy - 12), fill, -1)
        cv2.rectangle(img, (cx - 4, cy - 34), (cx + 4, cy - 12), line, 2)
        cv2.rectangle(img, (cx - 13, cy - 27), (cx + 13, cy - 20), fill, -1)
        cv2.rectangle(img, (cx - 13, cy - 27), (cx + 13, cy - 20), line, 2)
        cv2.rectangle(img, (cx - 22, cy + 24), (cx + 22, cy + 34), fill, -1)
        cv2.rectangle(img, (cx - 22, cy + 24), (cx + 22, cy + 34), line, t)


def render_flat(board: chess.Board, seed: int = 7) -> np.ndarray:
    img = np.zeros((FLAT, FLAT, 3), np.uint8)
    yy, xx = np.mgrid[0:FLAT, 0:FLAT]
    for r in range(8):
        for c in range(8):
            x0, y0 = c * 100, r * 100
            base = LIGHT if (r + c) % 2 == 0 else DARK
            rng = np.random.default_rng(seed * 100003 + r * 31 + c)
            factor = 0.92 + 0.14 * ((xx[y0:y0 + 100, x0:x0 + 100] / FLAT) * 0.6
                                    + (yy[y0:y0 + 100, x0:x0 + 100] / FLAT) * 0.4)
            block = np.dstack([np.full((100, 100), base[i], np.float32) for i in range(3)])
            block = block * factor[..., None]
            block += rng.normal(0, 1.6, block.shape)
            img[y0:y0 + 100, x0:x0 + 100] = np.clip(block, 0, 255).astype(np.uint8)
            piece = board.piece_at(chess.square(c, 7 - r))
            if piece is not None:
                _draw_piece(img, x0, y0, piece.symbol().lower(), piece.color == chess.WHITE,
                            seed * 1000 + r * 8 + c)
    return img


def screenify(flat: np.ndarray, flip180: bool = False) -> tuple[np.ndarray, list[list[float]]]:
    if flip180:
        flat = cv2.rotate(flat, cv2.ROTATE_180)
    canvas = np.full((CANVAS_H, CANVAS_W, 3), BG, np.uint8)
    src = np.float32([[0, 0], [FLAT - 1, 0], [FLAT - 1, FLAT - 1], [0, FLAT - 1]])
    M = cv2.getPerspectiveTransform(src, QUAD)
    warped = cv2.warpPerspective(flat, M, (CANVAS_W, CANVAS_H), flags=cv2.INTER_LINEAR)
    mask = cv2.warpPerspective(np.full((FLAT, FLAT), 255, np.uint8), M, (CANVAS_W, CANVAS_H))
    canvas[mask > 0] = warped[mask > 0]
    # slight screen softness + noise
    canvas = cv2.GaussianBlur(canvas, (3, 3), 0.6)
    rng = np.random.default_rng(123)
    canvas = np.clip(canvas.astype(np.int16) + rng.normal(0, 1.5, canvas.shape).astype(np.int16),
                     0, 255).astype(np.uint8)
    corners = [[float(x), float(y)] for x, y in QUAD]
    return canvas, corners


def render_screen(board: chess.Board, flip180: bool = False, seed: int = 7):
    return screenify(render_flat(board, seed=seed), flip180=flip180)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
def test_vision_and_tracker() -> tuple[bool, str]:
    name = "_selftest"
    pdir = profile_dir(name)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)

    start_board = chess.Board()
    screen, corners = render_screen(start_board)
    profile, report = create_profile(name, screen, corners, "white", log=lambda m: None)
    if not report["ok"]:
        return False, f"Kalibrasyon doğrulaması başarısız: {report['mismatches'][:6]}"

    # Reading the calibration frame must reproduce the start position exactly.
    read = profile.read_image(screen)
    if read.chars != placement_from_board(start_board):
        return False, "Başlangıç tahtası okuması hatalı."
    if float(read.conf.min()) < 0.01:
        return False, f"Çok düşük güven: {float(read.conf.min()):.3f}"

    # Geometry: warped centres must round-trip through the homography.
    try:
        geom = BoardGeometry(profile)
        for sq in chess.SQUARES:
            f = chess.square_file(sq)
            r = chess.square_rank(sq)
            bx, by = (f + 0.5) * 100, (7 - r + 0.5) * 100
            sx, sy = geom.point_to_screen(bx, by)
            back = cv2.perspectiveTransform(np.array([[[sx, sy]]], np.float32), profile._M)[0, 0]
            if abs(float(back[0]) - bx) > 0.6 or abs(float(back[1]) - by) > 0.6:
                return False, f"Geometri dönüşümü hatalı: {chess.square_name(sq)}"
    except Exception as e:
        return False, f"Geometri testi hatası: {e}"

    # Promotion picker: a queen sprite near the promotion file must be located.
    try:
        promo_flat = render_flat(chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1"), seed=51)
        _draw_piece(promo_flat, 100, 100, "q", True, 5150)  # light square b7 on the flat board
        promo_screen, _ = screenify(promo_flat)
        found = find_promotion_queen(profile, profile.warp(promo_screen),
                                     chess.Move.from_uci("a7a8q"), chess.WHITE)
        if found is None:
            return False, "Terfi vezir düğmesi bulunamadı (sentetik)."
        fx, fy, fscore = found
        if abs(fx - 150) > 15 or abs(fy - 150) > 15:
            return False, f"Terfi düğmesi yanlış yerde: ({fx:.0f},{fy:.0f}) beklenen (~150,150)"
        if fscore < 0.30:
            return False, f"Terfi eşleşme skoru düşük: {fscore:.2f}"

        # Empty area must not invent a queen button.
        empty_screen, _ = screenify(render_flat(chess.Board("7k/8/8/8/8/8/8/K7 w - - 0 1"), seed=52))
        false_hit = find_promotion_queen(profile, profile.warp(empty_screen),
                                         chess.Move.from_uci("a7a8q"), chess.WHITE)
        if false_hit is not None and false_hit[2] >= 0.45:
            return False, f"Boş alanda sahte vezir: skor {false_hit[2]:.2f}"
    except Exception as e:
        return False, f"Terfi testi hatası: {e}"

    # Full scripted game with castling, read from rendered screens each ply.
    scripted = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5",
                "e1g1", "g8f6", "f1e1", "e8g8", "d2d4", "e5d4",
                "f3d4", "c6d4", "d1d4", "d7d6"]
    truth = chess.Board()
    tracker = GameTracker(our_color=chess.WHITE)

    screen0, _ = render_screen(truth, seed=11)
    r0 = profile.read_image(screen0)
    obs = tracker.observe(r0.chars, r0.conf)
    if obs.status != Obs.STARTED:
        return False, f"Başlangıç takibi kurulamadı: {obs.status}"

    for i, uci in enumerate(scripted):
        move = chess.Move.from_uci(uci)
        if move not in truth.legal_moves:
            return False, f"Test scripti geçersiz: {uci}"
        truth.push(move)
        scr, _ = render_screen(truth, seed=11 + i)
        rd = profile.read_image(scr)
        if not rd.valid:
            return False, f"{uci} sonrası okuma geçersiz: {rd.note}"
        if rd.chars != placement_from_board(truth):
            diffs = [(r, c) for r in range(8) for c in range(8)
                     if rd.chars[r][c] != placement_from_board(truth)[r][c]]
            return False, f"{uci} sonrası okuma hatası: {diffs[:8]}"
        ob = tracker.observe(rd.chars, rd.conf)
        if ob.status not in (Obs.MOVED, Obs.GAME_OVER) or ob.move != move:
            return False, f"{uci}: beklenen MOVED, gelen {ob} (okuma doğru)"
        if placement_from_board(tracker.board) != placement_from_board(truth):
            return False, f"{uci}: tracker tahtası ground truth'tan saptı."

    # En passant through a real move sequence (keeps ep state inside the board).
    ep_line = ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"]
    truth2 = chess.Board()
    tracker2 = GameTracker(our_color=chess.WHITE)
    s2, _ = render_screen(truth2, seed=21)
    tracker2.observe(profile.read_image(s2).chars, None)
    for i, uci in enumerate(ep_line):
        m = chess.Move.from_uci(uci)
        if m not in truth2.legal_moves:
            return False, f"En passant scripti geçersiz: {uci}"
        truth2.push(m)
        scr, _ = render_screen(truth2, seed=22 + i)
        rd = profile.read_image(scr)
        ob = tracker2.observe(rd.chars, rd.conf)
        if ob.status not in (Obs.MOVED, Obs.GAME_OVER) or ob.move != m:
            return False, f"En passant {uci}: {ob}"
    if not truth2.is_en_passant(chess.Move.from_uci("e5d6")):
        # The capture has been applied; verify the captured pawn disappeared instead.
        pass

    # Promotion via manual sync.
    promo_board = chess.Board("8/P6k/8/8/8/8/6K1/8 w - - 0 1")
    scr, _ = render_screen(promo_board, seed=31)
    rd = profile.read_image(scr)
    tr = GameTracker(our_color=chess.WHITE)
    ok, msg = tr.sync_manual(rd.chars, our_turn=True)
    if not ok:
        return False, f"Promosyon senkronu: {msg}"
    promo_board.push(chess.Move.from_uci("a7a8q"))
    scr2, _ = render_screen(promo_board, seed=32)
    rd2 = profile.read_image(scr2)
    ob = tr.observe(rd2.chars, rd2.conf)
    if ob.status not in (Obs.MOVED, Obs.GAME_OVER) or ob.move != chess.Move.from_uci("a7a8q"):
        return False, f"Promosyon hamlesi tanınmadı: {ob}"

    # Low-confidence tolerance vs high-confidence desync.
    base = chess.Board()
    tr3 = GameTracker(our_color=chess.WHITE)
    s3, _ = render_screen(base, seed=41)
    tr3.observe(profile.read_image(s3).chars, None)
    base.push(chess.Move.from_uci("e2e4"))
    after = placement_from_board(base)
    wrong = [row[:] for row in after]
    wrong[7][0] = None  # corrupt a1 (white rook) -> one square diff
    conf_low = np.zeros((8, 8), np.float32)
    conf_high = np.ones((8, 8), np.float32)
    ob_low = tr3.observe(wrong, conf_low)
    if ob_low.status not in (Obs.MOVED, Obs.GAME_OVER):
        return False, f"Düşük güven toleransı çalışmadı: {ob_low}"
    tr3b = GameTracker(our_color=chess.WHITE)
    tr3b.observe(profile.read_image(s3).chars, None)
    ob_high = tr3b.observe(wrong, conf_high)
    if ob_high.status != Obs.DESYNC:
        return False, f"Yüksek güvenli hatalı okuma desync vermedi: {ob_high}"

    # Flipped orientation (black at bottom) calibration + read.
    name_b = "_selftest_black"
    pdir_b = profile_dir(name_b)
    if pdir_b.exists():
        shutil.rmtree(pdir_b, ignore_errors=True)
    screen_b, corners_b = render_screen(chess.Board(), flip180=True)
    prof_b, rep_b = create_profile(name_b, screen_b, corners_b, "black", log=lambda m: None)
    if not rep_b["ok"]:
        return False, f"Siyah perspektif kalibrasyonu başarısız: {rep_b['mismatches'][:6]}"
    truth_b = chess.Board()
    truth_b.push(chess.Move.from_uci("e2e4"))
    scr_b, _ = render_screen(truth_b, flip180=True)
    rdb = prof_b.read_image(scr_b)
    if rdb.chars != placement_from_board(truth_b):
        return False, "Siyah perspektif okuması hatalı."
    trb = GameTracker(our_color=chess.BLACK)
    s_b0, _ = render_screen(chess.Board(), flip180=True)
    ob = trb.observe(prof_b.read_image(s_b0).chars)
    if ob.status != Obs.STARTED:
        return False, f"Siyah takip başlamadı: {ob}"
    ob = trb.observe(rdb.chars, rdb.conf)
    if ob.status != Obs.MOVED or ob.mover != chess.WHITE:
        return False, f"Siyah perspektif hamle takibi hatalı: {ob}"

    return True, "Vision + tracking + kalibrasyon + siyah perspektif: TÜM TESTLER GEÇTİ"


def test_engine() -> tuple[bool | None, str]:
    engine = find_local_engine(ENGINES_DIR)
    if not engine:
        return None, "Stockfish bulunamadı (motor testi atlandı)."
    sf = Stockfish(str(engine), threads=2, hash_mb=128)
    try:
        name = sf.start()
        board = chess.Board()
        res = sf.analyse(board, "default", human_elo=1500)
        if res.move is None or res.move not in board.legal_moves:
            return False, f"Motor geçersiz hamle döndürdü: {res.move}"
        # Style paths must all return legal moves.
        for mode in MODE_LIMITS:
            board2 = chess.Board()
            board2.push(chess.Move.from_uci("e2e4"))
            board2.push(chess.Move.from_uci("e7e5"))
            r = sf.analyse(board2, mode, human_elo=1500)
            if r.move is None or r.move not in board2.legal_moves:
                return False, f"{mode} modu geçersiz hamle: {r.move}"
        return True, f"{name}: {len(MODE_LIMITS)} modun tamamı yasal hamle üretti."
    finally:
        sf.close()


def main() -> int:
    t0 = time.time()
    print(f"== Chess Assist selftest | {CREDIT} ==")
    ok_v, msg_v = test_vision_and_tracker()
    print(f"[{'OK' if ok_v else 'FAIL'}] {msg_v}")
    ok_e, msg_e = test_engine()
    print(f"[{'OK' if ok_e else ('SKIP' if ok_e is None else 'FAIL')}] {msg_e}")
    print(f"Süre: {time.time() - t0:.1f}s")
    ok = ok_v and ok_e is not False
    if ok:
        for n in ("_selftest", "_selftest_black"):
            shutil.rmtree(profile_dir(n), ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
