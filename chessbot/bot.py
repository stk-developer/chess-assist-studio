# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import queue
import random
import time
import traceback
from pathlib import Path

import chess
import cv2
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from .automation import (
    AutomationAbort,
    BoardGeometry,
    MousePlayer,
    find_promotion_piece,
)
from .config import LOGS_DIR, MODES, Settings
from .branding import CREDIT
from .engine import EngineError, Stockfish
from .boardutil import placement_diff, placement_from_board, start_placement
from .tracking import GameTracker, Obs, Observation
from .vision import BoardRead, Profile, ScreenGrabber, load_profile, rotate_read


def _fmt_turn(board: chess.Board | None) -> str:
    if not board:
        return ""
    return "beyaz" if board.turn == chess.WHITE else "siyah"


class BotWorker(QThread):
    sig_log = pyqtSignal(str)
    sig_status = pyqtSignal(dict)
    sig_best = pyqtSignal(dict)
    sig_error = pyqtSignal(str)

    def __init__(self, settings: Settings, initial_fen: str = "", initial_color: str = ""):
        super().__init__()
        self.st = settings
        self._stop = False
        self._cmd_q: queue.Queue[str] = queue.Queue()
        self._last_read: BoardRead | None = None
        self._last_move_uci = ""
        self._engine_name = ""
        self._log_file = LOGS_DIR / "run.log"
        self._last_debug_save = 0.0
        # Set by _run_inner; defaults keep _status safe if it fires early.
        self._our_color: chess.Color = chess.WHITE
        self.tracker: GameTracker | None = None
        self._pending: dict | None = None
        self._suspended_promotion: dict | None = None
        self._last_analyzed: str | None = None
        self._profile: Profile | None = None
        self._engine: Stockfish | None = None
        self._grabber: ScreenGrabber | None = None
        self._initial_fen = initial_fen
        self._tracking_ready = False
        self._initial_color = initial_color
        self._auto_orientation = settings.board_color == "auto"
        self._orientation_ready = not self._auto_orientation
        self._orientation_candidate = None
        self._orientation_samples = 0
        self._orientation_changing = False
        self._orientation_message_at = 0.0
        self._analysis_cache = None

    # ---- public control ----------------------------------------------
    def stop(self) -> None:
        self._stop = True
        if self._engine is not None:
            self._engine.cancel_analysis()

    def request_sync(self, our_turn: bool) -> None:
        self._cmd_q.put("me" if our_turn else "them")

    def request_autoplay(self, enabled: bool) -> None:
        # The immediate flag also stops a delay/drag before the worker consumes
        # its queue. Mode changes take effect without restarting the session.
        self.st.suggest_only = not bool(enabled)
        self._cmd_q.put("autoplay:on" if enabled else "autoplay:off")

    def _mouse_interrupted(self) -> bool:
        return (self._stop or self.st.suggest_only or not self._cmd_q.empty()
                or not self._orientation_ready or self._orientation_changing)

    # ---- logging ------------------------------------------------------
    def log(self, msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        self.sig_log.emit(line)
        try:
            with self._log_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    # ---- status -------------------------------------------------------
    def _status(self, state: str, message: str = "") -> dict:
        b = getattr(self, "tracker", None)
        board = b.board if b else None
        return {
            "state": state,
            "fen": board.fen() if board else "",
            "turn": _fmt_turn(board),
            "our_turn": bool(board and board.turn == self._our_color),
            "sync_needed": board is None,
            "tracking_ready": self._tracking_ready,
            "pending": False,
            "mode": MODES.get(self.st.mode, {}).get("label", self.st.mode),
            "engine": self._engine_name,
            "message": message,
            "last_move": self._last_move_uci,
            "confidence": float(self._last_read.mean_conf) if self._last_read else 0.0,
            "game_over": bool(board and board.is_game_over()),
            "result": board.result() if board and board.is_game_over() else "",
            "board_color": "white" if self._our_color == chess.WHITE else "black",
            "orientation_ready": self._orientation_ready and not self._orientation_changing,
            "suggest_only": self.st.suggest_only,
        }

    def _emit(self, state: str, message: str = "") -> None:
        if (self._pending and self._pending.get("wait_reported")
                and state in ("izliyor", "toparlanıyor", "renk aranıyor", "sıra aranıyor")):
            state = "hamle bekleniyor"
            message = "Gönderilen hamle henüz doğrulanamadı. " + message
        st = self._status(state, message)
        if hasattr(self, "_pending") and self._pending:
            st["pending"] = True
        self.sig_status.emit(st)

    def _clear_overlay(self) -> None:
        self.sig_best.emit({"move": ""})

    # ---- main ---------------------------------------------------------
    def run(self) -> None:
        try:
            self._run_inner()
        except AutomationAbort as e:
            self.log(f"Otomasyon durdu: {e}")
            self.sig_error.emit(str(e))
        except EngineError as e:
            self.log(f"Motor hatası: {e}")
            self.sig_error.emit(str(e))
        except Exception as e:
            self.log(f"Kritik hata: {e}")
            self.log(traceback.format_exc())
            self.sig_error.emit(f"Kritik hata: {e}")
        finally:
            self._stop = True
            try:
                if self._grabber:
                    self._grabber.close()
            except Exception:
                pass
            try:
                if self._engine:
                    self._engine.close()
            except Exception:
                pass
            self._grabber = None
            self._engine = None

    def _handle_commands(self, grabber: ScreenGrabber, tracker: GameTracker) -> bool:
        while True:
            try:
                cmd = self._cmd_q.get_nowait()
            except queue.Empty:
                return True
            if cmd == "stop":
                self._stop = True
            elif cmd in ("autoplay:on", "autoplay:off"):
                # st.suggest_only is already set immediately by request_autoplay.
                self._last_analyzed = None
                if cmd == "autoplay:off":
                    if self._pending and self._pending["move"].promotion:
                        self._suspended_promotion = self._pending.copy()
                    self._pending = None
                elif self._suspended_promotion:
                    if (tracker.board is not None
                            and tracker.board.fen() == self._suspended_promotion["fen"]):
                        self._pending = dict(self._suspended_promotion, resume_promotion=True,
                                             at=time.time(), wait_reported=False)
                    self._suspended_promotion = None
                self._clear_overlay()
                self.log("Otomatik oynatma " + ("KAPALI; yalnızca öneri." if self.st.suggest_only
                                                else "AÇIK; doğrulanan sırada hamle oynanacak."))
                self._emit("izliyor", "Yalnızca öneri açık; fare hamle yapmaz." if self.st.suggest_only
                           else "Otomatik oynatma açık; tahta ve sıra doğrulanıyor.")
            elif cmd in ("me", "them"):
                if (not self._orientation_ready or self._orientation_changing
                        or self._last_read is None or not self._last_read.valid):
                    self.log("Senkron: geçerli tahta okuması yok.")
                    continue
                ok, msg = tracker.sync_manual(self._last_read.chars, our_turn=(cmd == "me"))
                self.log(msg)
                self._pending = None
                self._suspended_promotion = None
                self._last_analyzed = None
                self._clear_overlay()
                if ok:
                    self._tracking_ready = True
                    self._desync_streak = 0
                    self._invalid_streak = 0
                    self._precheck_fails = 0
                    self._emit("senkron", msg)
                else:
                    self.sig_error.emit(msg)
        return True

    def _orient_read(self, profile: Profile, warped: np.ndarray,
                     read: BoardRead, tracker: GameTracker) -> BoardRead | None:
        """Confirm the physical view before mapping chess squares or sending input.

        An active game's piece distribution never changes its orientation. A
        view flip must reproduce the known board after 180-degree remapping,
        or show a new starting arrangement. No history is discarded on a flip.
        """
        if not self._auto_orientation:
            return read
        if not read.valid:
            return read if self._orientation_ready and not self._orientation_changing else None
        current = profile.color_at_bottom
        opposite = "black" if current == "white" else "white"
        rotated = rotate_read(read)
        candidate = None
        confidence = 0.0
        def confident(sample):
            occupied = [(r, c) for r in range(8) for c in range(8)
                        if sample.chars[r][c] is not None]
            return sample.valid and len(occupied) >= 2 and sum(
                float(sample.conf[r][c]) >= 0.08 for r, c in occupied) >= min(8, len(occupied))

        read_confident, rotated_confident = confident(read), confident(rotated)
        if tracker.board is not None:
            expected = placement_from_board(tracker.board)
            if read_confident and read.chars == expected:
                candidate, confidence = current, 1.0
            elif rotated_confident and rotated.chars == expected:
                candidate, confidence = opposite, 1.0
            elif read_confident or rotated_confident:
                # A move can complete while the board is being flipped. Compare
                # legal successors without altering the tracker's verified state.
                for move in tracker.board.legal_moves:
                    after = tracker.board.copy(stack=False)
                    after.push(move)
                    following = placement_from_board(after)
                    if read_confident and read.chars == following:
                        candidate, confidence = current, 1.0
                        break
                    if rotated_confident and rotated.chars == following:
                        candidate, confidence = opposite, 1.0
                        break
            if candidate is None:
                # A paused game or a view flip can skip several plies. Probe
                # both mappings on isolated trackers, using the same bounded
                # legal recovery as normal tracking. The real tracker commits
                # only after the orientation and repeated frame are confirmed.
                supported = []
                for color, sample, trusted in ((current, read, read_confident),
                                               (opposite, rotated, rotated_confident)):
                    if not trusted or len(placement_diff(expected, sample.chars)) > 12:
                        continue
                    probe = GameTracker(our_color=tracker.our_color, low_conf=tracker.low_conf,
                                        recovery_depth=tracker.recovery_depth)
                    probe.board = tracker.board.copy()
                    observation = probe.observe(sample.chars, sample.conf)
                    if (observation.status in (Obs.MOVED, Obs.RECOVERED, Obs.GAME_OVER)
                            and placement_from_board(probe.board) == sample.chars):
                        supported.append(color)
                if len(supported) == 1:
                    candidate, confidence = supported[0], 1.0
        if candidate is None:
            if read_confident and read.chars == start_placement():
                candidate, confidence = current, 1.0
            elif rotated_confident and rotated.chars == start_placement():
                candidate, confidence = opposite, 1.0
            elif not self._orientation_ready:
                detection = profile.detect_orientation(warped, read)
                candidate, confidence = detection.color, detection.confidence
        if candidate not in ("white", "black") or confidence < 0.65:
            self._orientation_candidate = None
            self._orientation_samples = 0
            # While a suspected view flip is unresolved, never reuse old mouse
            # coordinates. A known canonical frame above releases the hold.
            return read if self._orientation_ready and not self._orientation_changing else None
        if self._orientation_ready and candidate == current:
            self._orientation_changing = False
            self._orientation_candidate = None
            self._orientation_samples = 0
            return read
        if candidate != self._orientation_candidate:
            self._orientation_candidate = candidate
            self._orientation_samples = 1
        else:
            self._orientation_samples += 1
        self._orientation_changing = True
        self._tracking_ready = False
        self._last_analyzed = None
        self._clear_overlay()
        if self._orientation_samples < 2:
            return None
        changed = candidate != current
        profile.color_at_bottom = candidate
        self._our_color = candidate == "white"
        tracker.our_color = self._our_color
        self._orientation_ready = True
        self._orientation_changing = False
        self._orientation_candidate = None
        self._orientation_samples = 0
        self._pending = None
        self._suspended_promotion = None
        self._last_seen = None
        self._last_move_uci = ""
        self.log(f"Renk otomatik algılandı: {'beyaz' if self._our_color else 'siyah'} altta; "
                 "okuma ve fare yönü güncellendi.")
        self._emit("izliyor", f"{'Beyaz' if self._our_color else 'Siyah'} altta algılandı; "
                   "bu renkle oynanacak.")
        return rotated if changed else read

    def _run_inner(self) -> None:
        st = self.st
        if not st.profile:
            raise RuntimeError("Profil seçilmedi. Önce tahtayı kalibre et.")
        profile: Profile = load_profile(st.profile)
        color = st.board_color if st.board_color in ("white", "black") else (
            self._initial_color if self._initial_color in ("white", "black") else profile.color_at_bottom)
        profile.color_at_bottom = color
        if not st.engine_path or not Path(st.engine_path).exists():
            raise RuntimeError("Stockfish bulunamadı. 'Motor indir' butonunu kullan.")
        self._our_color = color == "white"

        tracker = GameTracker(our_color=self._our_color)
        if (self._initial_fen and (not self._initial_color or self._initial_color == color)
                and tracker.restore(self._initial_fen)):
            self.log("Son doğrulanan konum yüklendi; ekranla yeniden eşleştiriliyor.")
        self.tracker = tracker
        self._tracking_ready = False
        self._profile = profile
        self._pending: dict | None = None
        self._last_analyzed: str | None = None
        self._last_seen: tuple | None = None
        self._desync_streak = 0
        self._invalid_streak = 0
        self._precheck_fails = 0
        self._last_emit = 0.0
        self._last_read_time = 0.0
        self._last_frame = None

        self.log(f"Profil: {profile.name} ({'otomatik renk' if self._auto_orientation else color + ' altta'}) "
                 f"— mod: {st.mode}")
        self.log(CREDIT)
        self.log("Stockfish başlatılıyor...")
        engine = Stockfish(st.engine_path, st.threads, st.hash_mb,
                           max_time=getattr(st, "max_think_seconds", 8.0))
        self._engine = engine
        self._engine_name = engine.start()
        self.log(f"Motor: {self._engine_name}")
        grabber = ScreenGrabber(profile.bbox)
        self._grabber = grabber
        ox, oy = profile.bbox[0], profile.bbox[1]
        mouse = MousePlayer(humanize=st.humanize_mouse, stop_requested=self._mouse_interrupted)
        geom = BoardGeometry(profile)
        self.log(f"Tahta yakalanıyor: bbox={profile.bbox}. Otomasyon "
                 f"{'KAPALI (öneri)' if st.suggest_only else 'AÇIK'}.")
        self._emit("başladı", "Tahta izleniyor.")

        while not self._stop:
            self._handle_commands(grabber, tracker)
            if self._stop:
                break
            self._pending_watchdog()

            try:
                screen = grabber.grab()
                warped = profile.warp(screen, (ox, oy))
            except Exception as e:
                self._tracking_ready = False
                self._last_seen = None
                self._last_analyzed = None
                self._clear_overlay()
                self.log(f"Ekran yakalama hatası: {e}")
                self._emit("toparlanıyor", "Ekran yakalanamıyor; görüntü dönünce otomatik devam edilecek.")
                time.sleep(0.4)
                continue

            small = cv2.resize(cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY),
                               (120, 120), interpolation=cv2.INTER_AREA)
            if self._last_frame is not None:
                diff = float(cv2.absdiff(small, self._last_frame).mean())
                if diff > 1.1:
                    self._last_frame = small
                    time.sleep(0.03)
                    continue
            self._last_frame = small

            now = time.time()
            if now - self._last_read_time < 0.09:
                time.sleep(0.03)
                continue
            self._last_read_time = now

            read = profile.read_warped(warped)
            if self._stop:
                break
            read = self._orient_read(profile, warped, read, tracker)
            if read is None:
                self._tracking_ready = False
                self._last_seen = None
                self._last_analyzed = None
                self._last_read = None
                if now - self._orientation_message_at > 1.0:
                    self._orientation_message_at = now
                    self._emit("renk aranıyor", "Alttaki taşların rengi doğrulanıyor; tahta tamamen görünür olsun.")
                continue
            self._last_read = read

            if (self._pending and self._pending.get("resume_promotion")
                    and not self._mouse_interrupted() and tracker.board is not None):
                self._pending.pop("resume_promotion")
                move = self._pending["move"]
                after = tracker.board.copy(stack=False)
                after.push(move)
                if (read.valid and read.chars not in (placement_from_board(tracker.board),
                                                     placement_from_board(after))):
                    # A different legal position may have appeared while input
                    # was suspended. Reconcile it without clicking an old picker.
                    self._pending = None
                else:
                    self._try_promotion(profile, grabber, (ox, oy), geom, mouse,
                                        tracker.board, move, self._our_color)
                    self._last_seen = None
                    continue

            if not read.valid:
                self._tracking_ready = False
                self._last_seen = None
                self._last_analyzed = None
                self._clear_overlay()
                self._invalid_streak += 1
                if self._invalid_streak in (3, 15):
                    self.log(f"Tahta okuması geçersiz: {read.note}")
                if self._invalid_streak == 15:
                    # Menus/highlights can hide pieces; keep the verified game and
                    # its castling/en-passant history until a legal image returns.
                    self._save_debug(warped, read, "invalid")
                if now - self._last_emit > 1.0:
                    self._last_emit = now
                    self._emit("toparlanıyor", f"Tahta netleşince otomatik devam edecek: {read.note}")
                if self._invalid_streak == 60:
                    self._save_debug(warped, read, "invalid")
                    self.log("Görüntü uzun süredir okunamıyor; tahta görünürlüğünü ve profili kontrol et. "
                             "Son yasal konum tutuluyor, otomatik toparlama açık.")
                continue
            self._invalid_streak = 0

            key = tuple(tuple(r) for r in read.chars)
            if key != self._last_seen:
                self._last_seen = key
                time.sleep(0.03)
                continue

            obs = tracker.observe(read.chars, read.conf)
            self._tracking_ready = obs.status in (
                Obs.UNCHANGED, Obs.STARTED, Obs.NEW_GAME, Obs.MOVED, Obs.RECOVERED, Obs.GAME_OVER)
            now = time.time()
            if obs.status == Obs.UNCHANGED:
                self._desync_streak = 0
                self._check_pending(tracker, mouse, geom)
            elif obs.status in (Obs.STARTED, Obs.NEW_GAME):
                self._desync_streak = 0
                self._pending = None
                self._suspended_promotion = None
                self._last_analyzed = None
                self._last_move_uci = ""
                self._precheck_fails = 0
                self._clear_overlay()
                self.log(obs.message or obs.status)
                self._emit("izliyor", obs.message)
            elif obs.status in (Obs.MOVED, Obs.RECOVERED, Obs.GAME_OVER):
                self._desync_streak = 0
                self._last_analyzed = None
                self._precheck_fails = 0
                mover = "biz" if obs.mover == self._our_color else "rakip"
                assert obs.move is not None
                self._last_move_uci = obs.move.uci()
                if obs.status == Obs.RECOVERED or len(obs.moves) > 1:
                    self.log(obs.message + " " + " → ".join(m.uci() for m in obs.moves))
                elif obs.diff:
                    self.log(f"{mover} hamlesi (tolerans {obs.diff}): {obs.move.uci()}")
                else:
                    self.log(f"{mover} hamlesi: {obs.move.uci()}")
                self._pending = None
                self._suspended_promotion = None
                self._clear_overlay()
                if obs.status == Obs.GAME_OVER:
                    self.log(f"Oyun bitti: {tracker.board.result()}")
                    self._emit("bitti", f"Oyun bitti — {tracker.board.result()}")
                else:
                    self._emit("izliyor", obs.message or f"{mover}: {obs.move.uci()}")
            elif obs.status in (Obs.NEED_SYNC, Obs.WAITING):
                self._last_analyzed = None
                self._clear_overlay()
                if now - self._last_emit > 1.0:
                    self._last_emit = now
                    self._emit("sıra aranıyor" if tracker.board is None else "toparlanıyor", obs.message)
                continue
            elif obs.status == Obs.DESYNC:
                self._last_analyzed = None
                self._clear_overlay()
                self._desync_streak += 1
                if self._desync_streak == 1:
                    self.log(f"Desync: {obs.message}")
                    self._save_debug(warped, read, "desync")
                if now - self._last_emit > 1.0:
                    self._last_emit = now
                    self._emit("toparlanıyor", obs.message)
                continue
            elif obs.status == Obs.INVALID:
                self._last_analyzed = None
                self._clear_overlay()
                continue

            if self._stop:
                break

            if tracker.board is not None and tracker.board.is_game_over():
                self._check_pending(tracker, mouse, geom)
                if now - self._last_emit > 1.0:
                    self._last_emit = now
                    self._emit("bitti", f"Oyun bitti — {tracker.board.result()}")
                time.sleep(0.08)
                continue

            # Engine turn
            if (tracker.board is not None and not self._pending
                    and tracker.board.turn == self._our_color):
                fen_now = tracker.board.fen()
                if self._last_analyzed != fen_now:
                    self._last_analyzed = fen_now
                    stone = time.time()
                    self.log("Analiz ediliyor...")
                    self._emit("analiz", "Stockfish konumu değerlendiriyor…")
                    cache_key = (fen_now, st.mode, st.human_elo)
                    if self._analysis_cache and self._analysis_cache[0] == cache_key:
                        analysis = self._analysis_cache[1]
                    else:
                        analysis = engine.analyse(tracker.board, st.mode, st.human_elo)
                        self._analysis_cache = (cache_key, analysis)
                    if self._stop:
                        break
                    dur = time.time() - stone
                    if analysis.move is None or analysis.move not in tracker.board.legal_moves:
                        self.log("Motor geçerli hamle döndürmedi.")
                        self._emit("hata", "Motor geçerli hamle döndürmedi.")
                        self.sig_error.emit("Motor geçerli hamle döndürmedi.")
                        break
                    if tracker.board.fen() != fen_now:
                        continue
                    # A manual turn override queued during analysis invalidates
                    # this result before any recommendation or mouse action.
                    if not self._cmd_q.empty():
                        self._last_analyzed = None
                        continue
                    # The screen may change while a long Max/Brilliant search is
                    # running. Recheck before publishing an arrow, even in advice
                    # mode; keep the FEN-specific result through brief image noise.
                    if not self._analysis_position_matches(profile, grabber, (ox, oy), tracker, fen_now):
                        self._tracking_ready = False
                        self._last_seen = None
                        self._last_analyzed = None
                        self._clear_overlay()
                        self._emit("toparlanıyor", "Analiz sırasında görüntü değişti; güncel tahta doğrulanıyor.")
                        continue
                    san = analysis.pv_san[0] if analysis.pv_san else analysis.move.uci()
                    self.log(f"En iyi: {san} ({analysis.score_text}) süre={dur:.2f}s")
                    self.sig_best.emit({
                        "move": analysis.move.uci(),
                        "san": san,
                        "pv": " ".join(analysis.pv_san),
                        "score": analysis.score_text,
                        "fen": fen_now,
                        "mode": MODES.get(st.mode, {}).get("label", st.mode),
                        "board_color": profile.color_at_bottom,
                        "orientation_ready": self._orientation_ready,
                        "suggest_only": st.suggest_only,
                    })
                    reason = getattr(analysis, "info", {}).get("style_reason", "")
                    self._emit("öneri", f"Öneri: {san} ({analysis.score_text})" +
                               (" · Otomatik oynatma kapalı; yalnızca öneri." if st.suggest_only else "") +
                               (f" · {reason}" if reason else ""))
                    if st.suggest_only:
                        continue
                    delay = random.uniform(max(0.0, st.delay_min), max(st.delay_min, st.delay_max))
                    if not self._sleep_stop(delay):
                        if self._stop:
                            break
                        self._last_analyzed = None
                        continue
                    if not self._precheck(profile, grabber, (ox, oy), tracker, fen_now, analysis.move):
                        self._precheck_fails += 1
                        self._tracking_ready = False
                        self._last_seen = None
                        self._last_analyzed = None
                        self._clear_overlay()
                        self.log("Son kontrol başarısız: tahta beklenen pozisyonda değil; hamle iptal.")
                        self._emit("toparlanıyor", "Hamle öncesi görüntü değişti; tahta yeniden doğrulanıyor.")
                        self._sleep_stop(0.12)
                        continue
                    self._precheck_fails = 0
                    self._pending = {
                        "move": analysis.move,
                        "fen": fen_now,
                        "at": time.time(),
                        "retries": 0,
                        "promo_tried": False,
                    }
                    try:
                        self.log(f"Otomatik hamle uygulanıyor: {san} ({analysis.move.uci()}), "
                                 f"{profile.color_at_bottom} altta.")
                        mouse.play(analysis.move, geom, (0.0, 0.02))
                    except AutomationAbort:
                        raise
                    except Exception as e:
                        self.log(f"Fare otomasyonu hatası: {e}")
                        self._pending = None
                        self.sig_error.emit(f"Fare otomasyonu hatası: {e}")
                        break
                    if self._stop:
                        break
                    if analysis.move.promotion and st.auto_promotion:
                        self._try_promotion(profile, grabber, (ox, oy), geom, mouse,
                                            tracker.board, analysis.move, self._our_color)
            # status heartbeat
            now = time.time()
            if now - self._last_emit > 1.0:
                self._last_emit = now
                if tracker.board is None:
                    self._emit("sıra aranıyor", "Sıra yasal hamlelerden otomatik belirleniyor.")
                else:
                    self._emit("izliyor", f"Sıra: {_fmt_turn(tracker.board)}" +
                               (" · Otomatik oynatma kapalı; yalnızca öneri." if st.suggest_only else ""))

        self._clear_overlay()
        self.log("Worker durdu.")

    # ---- pending move verification -----------------------------------
    def _analysis_position_matches(self, profile, grabber, origin, tracker, fen_now) -> bool:
        if self._stop or not self._cmd_q.empty() or tracker.board is None or tracker.board.fen() != fen_now:
            return False
        try:
            read = profile.read_image(grabber.grab(), origin)
        except Exception:
            return False
        return (not self._stop and self._cmd_q.empty() and tracker.board.fen() == fen_now
                and read.valid and read.chars == placement_from_board(tracker.board))

    def _pending_watchdog(self) -> None:
        """Report unreadable post-input states even when recognition keeps exiting."""
        if not self._pending or self._pending.get("wait_reported"):
            return
        limit = 16.0 if self._pending["move"].promotion else 8.0
        if time.time() - self._pending["at"] < limit:
            return
        self._pending["wait_reported"] = True
        self.log("Gönderilen hamle henüz görüntüden doğrulanamadı; körlemesine yeniden tıklanmayacak.")
        self._emit("hamle bekleniyor", "Hamle doğrulanamadı; tahta veya terfi menüsü kapalı olabilir. "
                   "Tahtayı görünür tut; net görüntü gelince takip devam edecek.")

    def _sleep_stop(self, seconds: float) -> bool:
        end = time.time() + max(0.0, seconds)
        while time.time() < end:
            if self._stop or not self._cmd_q.empty():
                return False
            time.sleep(min(0.05, max(0.0, end - time.time())))
        return not self._stop and self._cmd_q.empty()

    def _precheck(self, profile: Profile, grabber: ScreenGrabber, origin: tuple[int, int],
                  tracker: GameTracker, fen_now: str, move: chess.Move) -> bool:
        if (self._mouse_interrupted() or tracker.board is None
                or tracker.board.fen() != fen_now):
            return False
        if move not in tracker.board.legal_moves:
            return False
        try:
            read = profile.read_image(grabber.grab(), origin)
        except Exception:
            return False
        if self._mouse_interrupted() or tracker.board.fen() != fen_now:
            return False
        if not read.valid:
            return False
        diffs = placement_diff(placement_from_board(tracker.board), read.chars)
        if not diffs:
            return True
        if len(diffs) > 1:
            return False
        r, c = diffs[0]
        after = tracker.board.copy(stack=False)
        after.push(move)
        decisive = placement_diff(placement_from_board(tracker.board), placement_from_board(after))
        return (r, c) not in decisive and float(read.conf[r][c]) < 0.12

    def _check_pending(self, tracker: GameTracker, mouse: MousePlayer,
                       geom: BoardGeometry) -> None:
        if self._stop or not self._pending or tracker.board is None:
            return
        if self.st.suggest_only:
            self._pending = None
            return
        if not self._cmd_q.empty() or not self._orientation_ready or self._orientation_changing:
            return
        p = self._pending
        move: chess.Move = p["move"]
        if tracker.board.fen() != p["fen"]:
            self._pending = None
            return
        elapsed = time.time() - p["at"]
        limit = 2.4
        if elapsed < limit:
            return
        if p["retries"] < 1:
            if self._profile is not None and self._grabber is not None:
                origin = (self._profile.bbox[0], self._profile.bbox[1])
                if not self._precheck(self._profile, self._grabber, origin, tracker, p["fen"], move):
                    return
            self.log("Hamle doğrulanamadı; tıkla-tıkla yöntemiyle bir kez daha deneniyor.")
            p["retries"] += 1
            p["at"] = time.time()
            try:
                mouse.play_clicks(move, geom)
                if (move.promotion and self.st.auto_promotion and not self._mouse_interrupted()
                        and self._profile is not None and self._grabber is not None):
                    origin = (self._profile.bbox[0], self._profile.bbox[1])
                    self._try_promotion(self._profile, self._grabber, origin, geom,
                                        mouse, tracker.board, move, self._our_color)
            except AutomationAbort:
                raise
            except Exception as e:
                self._pending = None
                raise RuntimeError(f"Yeniden oynama hatası: {e}") from e
            return
        self._pending = None
        self._last_analyzed = None
        self._emit("hata", "Hamle tahtada görünmedi; otomasyon durduruldu.")
        raise RuntimeError("Hamle iki denemede de uygulanmadı.")

    # ---- promotion -----------------------------------------------------
    def _try_promotion(self, profile: Profile, grabber: ScreenGrabber,
                        origin: tuple[int, int], geom: BoardGeometry,
                        mouse: MousePlayer, board: chess.Board, move: chess.Move,
                        color: chess.Color) -> None:
        if (not self.st.auto_promotion or self._mouse_interrupted()
                or not self._sleep_stop(0.55)):
            return
        try:
            warped = profile.warp(grabber.grab(), origin)
        except Exception as e:
            self.log(f"Terfi ekranı alınamadı: {e}")
            return
        # chess.com can auto-queen from site settings; clicking then would hit a
        # random square and move a piece. Confirm the move is not already applied.
        read = None
        try:
            after = board.copy(stack=False)
            after.push(move)
            read = profile.read_warped(warped)
            if read.valid and read.chars == placement_from_board(after):
                self.log("Terfi zaten uygulanmış; seçim menüsü atlandı.")
                return
        except Exception:
            read = None
        # Also skip the click when the drag clearly failed (pawn still on its square).
        if read is not None and read.valid:
            fr = 7 - chess.square_rank(move.from_square)
            fc = chess.square_file(move.from_square)
            pawn = "P" if color == chess.WHITE else "p"
            if read.chars[fr][fc] == pawn:
                self.log("Terfi: piyon kaynağında kaldı; menü tıklanmadı.")
                return
        piece = chess.piece_symbol(move.promotion or chess.QUEEN)
        found = find_promotion_piece(profile, warped, move, color, piece, min_score=0.50)
        if not found:
            self.log("Terfi seçim menüsü bulunamadı; veziri elle seç.")
            self._emit("terfi", "Terfi menüsü algılanamadı — istediğin taşa manuel tıkla.")
            return
        bx, by, score = found
        # The queen picker button can occupy the promotion square itself.
        sx, sy = geom.point_to_screen(bx, by)
        if self._mouse_interrupted():
            return
        self.log(f"Terfi: {piece.upper()} tıklanıyor (skor {score:.2f}).")
        mouse.click(sx, sy)

    # ---- debug ---------------------------------------------------------
    def _save_debug(self, warped: np.ndarray, read: BoardRead, tag: str) -> None:
        if not self.st.save_debug:
            return
        now = time.time()
        if now - self._last_debug_save < 5:
            return
        self._last_debug_save = now
        try:
            img = self._profile_debug_image(warped, read)
            path = LOGS_DIR / f"{tag}_{time.strftime('%H%M%S')}.png"
            cv2.imwrite(str(path), img)
            self.log(f"Debug görüntü: {path}")
        except Exception:
            pass

    def _profile_debug_image(self, warped: np.ndarray, read: BoardRead) -> np.ndarray:
        prof = getattr(self, "_profile", None)
        if prof is not None:
            return prof.debug_image(warped, read)
        return warped
