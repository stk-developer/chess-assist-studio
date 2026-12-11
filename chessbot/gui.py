# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QRect, QSize, QLocale, QTranslator, QLibraryInfo, QSignalBlocker
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QApplication,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QWidget,
    QDialog,
    QStackedWidget,
)

from .bot import BotWorker
from .branding import CREDIT, WINDOW_TITLE
from .config import (
    COLORS,
    ENGINES_DIR,
    LOGS_DIR,
    MODES,
    PROFILES_DIR,
    Settings,
    list_profiles,
    load_settings,
    save_settings,
)
from .engine_setup import find_local_engine
from .gui_widgets import (
    ArrowOverlay,
    CornerPicker,
    EngineProvisioner,
    HotkeyBridge,
    physical_to_qt,
    start_hotkeys,
)
from .vision import Profile, ScreenGrabber, create_profile, load_profile
from .design import ACCENT, GOLD
from .studio import PAGE_TITLES, build_studio, retranslate_studio
from .mini import MiniPanel
from .move_text import explain_move
from .i18n import tr, get_language, set_language, normalize_language
from .runtime_i18n import localize, source_text


_PANEL_OBSTRUCTION = "Panel tahtayı kapatıyor; paneli tahtanın dışına taşı. Otomatik oynatma kapalı (Sadece öneri)."


class WorkspaceStack(QStackedWidget):
    """Only the active workspace constrains the window's minimum size."""

    def minimumSizeHint(self):
        return self.currentWidget().minimumSizeHint() if self.currentWidget() else QSize(0, 0)

    def sizeHint(self):
        return self.currentWidget().sizeHint() if self.currentWidget() else QSize(0, 0)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings: Settings = load_settings()
        self.settings.language = set_language(self.settings.language)
        self.setLocale(QLocale(self.settings.language))
        self._install_dialog_language()
        self._turn_context: tuple[str, bool, bool] | None = None
        self._state_source = "Hazır"
        self._state_busy = False
        self._state_tone = ACCENT
        self._log_sources: deque[str] = deque(maxlen=1500)
        self.worker: BotWorker | None = None
        self.provisioner: EngineProvisioner | None = None
        self.overlay: ArrowOverlay | None = None
        self.active_profile: Profile | None = None
        self.engine_path: str = self.settings.engine_path
        self.last_best: dict | None = None
        self._closing = False
        self._engine_result = None
        self._engine_failure = ""
        self._after_download_start = False
        self._provision_cancelled = False
        self._overlay_notice_shown = False
        self._config_widgets: list[QWidget] = []
        self._loading_ui = True
        self._expanded_size = None
        self._rail_compact = False
        self._mini_mode = False
        self._studio_geometry = None
        self._studio_minimum = None
        self._resume_state = None
        self._worker_stopping = False
        self._terminal_error = ""
        self._detected_color = self.settings.board_color if self.settings.board_color in ("white", "black") else "white"
        self._orientation_ready = self.settings.board_color != "auto"
        self._syncing_autoplay = False
        self._pending_autoplay: bool | None = None
        self._preview_context = None
        self._panel_obstructed = False

        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.settings.always_on_top)
        avail = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1100, avail.width() - 64), min(760, avail.height() - 52))
        self.setMinimumSize(min(610, avail.width() - 32), min(520, avail.height() - 50))
        self._build_ui()
        self._load_settings_into_ui()
        self._refresh_profiles()
        self._autodetect_engine()
        self._setup_hotkeys()
        self._loading_ui = False
        self._on_motion_toggled(self.motion_check.isChecked())
        self._set_running(False)
        self._append_log(CREDIT)
        self._append_log("Hazır. F8 başlat/durdur, F10 acil durdur.")
        self._append_log("Kalibrasyon: tahtayı başlangıç diziliminde aç, 'Kalibre Et'.")
        self._update_mode_desc()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        build_studio(self)
        self.studio_root = self.takeCentralWidget()
        self.workspace = WorkspaceStack()
        self.workspace.setObjectName("workspace")
        self.workspace.addWidget(self.studio_root)
        self.mini_panel = MiniPanel()
        self.workspace.addWidget(self.mini_panel)
        self.setCentralWidget(self.workspace)
        self.mini_panel.start_requested.connect(self.start_bot)
        self.mini_panel.stop_requested.connect(self.stop_bot)
        self.mini_panel.expand_requested.connect(self._toggle_compact)
        self.mini_panel.pin_requested.connect(self.pin_check.setChecked)
        self.mini_panel.autoplay_requested.connect(self._on_autoplay_toggled)
        self.mini_panel.set_pinned(self.pin_check.isChecked())

    # ------------------------------------------------------------------
    # settings
    # ------------------------------------------------------------------
    def _load_settings_into_ui(self) -> None:
        st = self.settings
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(st.language)))
        idx = self.mode_combo.findData(st.mode)
        self.mode_combo.setCurrentIndex(max(0, idx))
        self.elo_spin.setValue(st.human_elo)
        self.max_time_spin.setValue(st.max_think_seconds)
        self._sync_autoplay_controls(not st.suggest_only)
        self.delay_min.setValue(st.delay_min)
        self.delay_max.setValue(st.delay_max)
        self.humanize.setChecked(st.humanize_mouse)
        self.auto_promo.setChecked(st.auto_promotion)
        self.show_overlay.setChecked(st.show_overlay)
        self.arrow_color.setCurrentIndex(max(0, self.arrow_color.findData(st.arrow_color)))
        self.arrow_width.setValue(st.arrow_width)
        self.arrow_opacity.setValue(st.arrow_opacity)
        self.highlight_check.setChecked(st.highlight_squares)
        self.motion_check.setChecked(st.ui_animations)
        self.save_debug.setChecked(st.save_debug)
        self.threads_spin.setValue(st.threads)
        self.hash_spin.setValue(st.hash_mb)
        ci = self.color_combo.findData(st.board_color)
        self.color_combo.setCurrentIndex(max(0, ci))

    def _save_settings_from_ui(self) -> None:
        st = self.settings
        st.language = normalize_language(self.language_combo.currentData())
        st.profile = str(self.profile_combo.currentData() or "")
        st.board_color = str(self.color_combo.currentData() or "auto")
        st.mode = str(self.mode_combo.currentData() or "default")
        st.suggest_only = self.suggest_only.isChecked()
        st.human_elo = int(self.elo_spin.value())
        st.max_think_seconds = float(self.max_time_spin.value())
        dmin, dmax = float(self.delay_min.value()), float(self.delay_max.value())
        if dmax < dmin:
            dmin, dmax = dmax, dmin
            self.delay_min.setValue(dmin)
            self.delay_max.setValue(dmax)
        st.delay_min, st.delay_max = dmin, dmax
        st.humanize_mouse = self.humanize.isChecked()
        st.auto_promotion = self.auto_promo.isChecked()
        st.show_overlay = self.show_overlay.isChecked()
        st.always_on_top = self.pin_check.isChecked()
        st.arrow_color = self.arrow_color.currentData() or "#43e6ac"
        st.arrow_width = self.arrow_width.value()
        st.arrow_opacity = self.arrow_opacity.value()
        st.highlight_squares = self.highlight_check.isChecked()
        st.ui_animations = self.motion_check.isChecked()
        st.save_debug = self.save_debug.isChecked()
        st.threads = int(self.threads_spin.value())
        st.hash_mb = int(self.hash_spin.value())
        st.engine_path = self.engine_path
        save_settings(st)

    def _on_language_changed(self, _index: int) -> None:
        """Translate the current widgets without interrupting an active session."""
        if self._loading_ui:
            return
        language = normalize_language(self.language_combo.currentData())
        previous = get_language()
        if language == previous:
            return
        message = source_text(self.message_label.text(), language=previous)
        state = self._state_source
        best = dict(self.last_best) if self.last_best else None
        terminal_error = source_text(self._terminal_error, language=previous)
        self.settings.language = set_language(language)
        self.setLocale(QLocale(language))
        self._install_dialog_language()
        retranslate_studio(self)
        with QSignalBlocker(self.profile_combo):
            for index in range(self.profile_combo.count()):
                if not self.profile_combo.itemData(index):
                    self.profile_combo.setItemText(index, tr("(profil yok)"))
        for label in (self.engine_label, self.rail_engine_note):
            for source in ("Motor bekleniyor", "Motor bulundu", "yok — BAŞLAT otomatik indirir",
                           "Başlatınca indirilir"):
                if label.text() == tr(source, language=previous):
                    label.setText(tr(source))
                    break
        self._retranslate_log()
        self.board_preview.retranslate()
        self.mini_panel.retranslate()
        self._on_page_changed(self.tabs.currentIndex())
        self._sync_autoplay_controls(not self.settings.suggest_only)
        self._refresh_session_summary()
        self._update_mode_desc()
        self._refresh_log_count()
        self._terminal_error = localize(terminal_error)
        self._set_state(state, busy=self._state_busy, tone=self._state_tone)
        self.message_label.setText(localize(message))
        self.message_label.setToolTip(localize(message))
        self._render_turn()
        self._mirror_mini_message()
        if best:
            self._on_best(best)
        else:
            self._clear_analysis()
        if self.overlay:
            self.overlay.update()
        save_settings(self.settings)

    def _install_dialog_language(self) -> None:
        app = QApplication.instance()
        previous = getattr(app, "_chess_dialog_translator", None)
        if previous is not None:
            app.removeTranslator(previous)
            previous.deleteLater()
        translator = QTranslator(app)
        code = "pt_BR" if self.settings.language == "pt" else self.settings.language
        folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load(f"qtbase_{code}", folder):
            app.installTranslator(translator)
        app._chess_dialog_translator = translator

    def _sync_autoplay_controls(self, enabled: bool) -> None:
        self._syncing_autoplay = True
        try:
            self.autoplay_check.setChecked(enabled)
            self.suggest_only.setChecked(not enabled)
            self.mini_panel.set_autoplay(enabled)
            self.autoplay_hint.setText(tr("Otomatik oynatma · fare açık" if enabled else
                                         "Sadece öneri · fare kapalı. Oynamak için anahtarı aç."))
        finally:
            self._syncing_autoplay = False

    def _on_suggest_only_toggled(self, suggest_only: bool) -> None:
        self._on_autoplay_toggled(not suggest_only)

    def _on_autoplay_toggled(self, enabled: bool) -> None:
        if self._syncing_autoplay:
            return
        enabled = bool(enabled)
        blocked = (enabled and not self._loading_ui and self.worker is not None and
                   self.active_profile is not None and not self._ensure_panel_clear())
        if blocked:
            enabled = False
        elif enabled:
            self._panel_obstructed = False
        changed = self.settings.suggest_only != (not enabled)
        self.settings.suggest_only = not enabled
        self._sync_autoplay_controls(enabled)
        self._refresh_session_summary()
        if self._loading_ui:
            return
        save_settings(self.settings)
        if self.worker is not None and changed and not self._worker_stopping:
            self._pending_autoplay = enabled
            self.worker.request_autoplay(enabled)
            self._clear_analysis()
        if changed:
            message = ("Otomatik oynatma açık; doğrulanan sıranda hamle yapılacak." if enabled else
                       "Sadece öneri: otomatik oynatma kapalı, fare ile hamle yapılmaz.")
            self.message_label.setText(localize(message))
            self._mirror_mini_message()
            if self.worker is not None and not enabled:
                self._set_state("Sadece öneri", tone="#82918c")
        if blocked:
            self._show_panel_obstruction()

    def _update_mode_desc(self) -> None:
        key = self.mode_combo.currentData()
        desc = MODES.get(str(key), {}).get("desc", "")
        self.mode_desc.setText(tr(desc))
        self.elo_spin.setEnabled(str(key) == "human" and self.worker is None)
        self.max_time_spin.setEnabled(str(key) == "max" and self.worker is None)
        self.threads_spin.setEnabled(str(key) != "max" and self.worker is None)
        if hasattr(self, "mode_tiles"):
            for mode, button in self.mode_tiles.items():
                button.setChecked(mode == key)
        self._refresh_session_summary()

    def _autodetect_engine(self) -> None:
        if self.engine_path and Path(self.engine_path).exists():
            self._set_engine_label(self.engine_path)
            return
        local = find_local_engine(ENGINES_DIR)
        if local:
            self.engine_path = str(local)
            self.settings.engine_path = self.engine_path
            save_settings(self.settings)
            self._set_engine_label(self.engine_path)
        else:
            self.engine_label.setText(tr("yok — BAŞLAT otomatik indirir"))
            self.rail_engine_note.setText(tr("Başlatınca indirilir"))

    def _set_engine_label(self, path: str) -> None:
        self.engine_label.setText(Path(path).name)
        self.engine_label.setToolTip(path)
        self.rail_engine_note.setText(tr("Motor bulundu"))

    # ------------------------------------------------------------------
    # profiles / calibration
    # ------------------------------------------------------------------
    def _refresh_profiles(self) -> None:
        current = self.settings.profile
        self.profile_combo.clear()
        names = list_profiles()
        for n in names:
            self.profile_combo.addItem(n, n)
        if not names:
            self.profile_combo.addItem(tr("(profil yok)"), "")
            return
        idx = self.profile_combo.findData(current)
        if idx < 0:
            idx = 0
            self.settings.profile = str(self.profile_combo.itemData(0))
        self.profile_combo.setCurrentIndex(idx)

    def calibrate(self) -> None:
        if self.worker is not None:
            QMessageBox.information(self, f"{tr('Kalibrasyon')} | {CREDIT}", tr("Önce otomasyonu durdur."))
            return
        color_key = str(self.color_combo.currentData() or "auto")
        color_label = COLORS.get(color_key, color_key).lower()
        orientation_step = ("2) Alttaki taşların rengi otomatik bulunur; beyaz veya siyah altta olabilir.\n"
                            if color_key == "auto" else
                            f"2) Tahtada {color_label} tarafı ALTTA olacak şekilde görünümü ayarla.\n")
        default_name = self.settings.profile or "neo3d"
        name, ok = QInputDialog.getText(self, f"{tr('Kalibrasyon profili')} | {CREDIT}",
                                        tr("Profil adı:"), text=default_name)
        if not ok or not name.strip():
            return
        text = (
            "Kalibrasyon adımları:\n\n"
            f"1) Tahtayı başlangıç diziliminde aç.\n"
            + orientation_step +
            "3) Tahta tamamen görünür olsun; üzerinde menü/pencere olmasın.\n"
            "4) Tahta koordinatlarını kapat (köşe karelerini kirletmesin).\n"
            "5) Tahtayı ana monitörde tut (çoklu ekranda ölçekleme karışabilir).\n\n"
            "Devam'a basınca ekran kararır. Tahtanın oyun alanının dört dış köşesine "
            "sırayla tıkla: SOL ÜST → SAĞ ÜST → SAĞ ALT → SOL ALT. "
            "Son tıktan hemen sonra ekran görüntüsü alınır."
        )
        reply = QMessageBox.question(self, f"{tr('Kalibrasyon')} | {CREDIT}", localize(text),
                                     QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                                     QMessageBox.StandardButton.Ok)
        if reply != QMessageBox.StandardButton.Ok:
            return

        self.hide()
        QApplication.processEvents()
        time.sleep(0.15)
        picker = CornerPicker()
        result = picker.exec()
        corners = list(picker.corners)
        picker.hide()
        picker.close()
        picker.deleteLater()
        if result != int(QDialog.DialogCode.Accepted) or len(corners) != 4:
            self.show()
            self.raise_()
            self._append_log("Kalibrasyon iptal edildi.")
            return

        for _ in range(4):
            QApplication.processEvents()
        time.sleep(0.18)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        grabber = None
        try:
            grabber = ScreenGrabber()
            screen = grabber.grab()
            ox, oy = grabber.origin
            self._append_log(f"Kalibrasyon görüntüsü alındı ({screen.shape[1]}x{screen.shape[0]}).")
            profile, report = create_profile(str(name), screen, corners, color_key,
                                             log=self._append_log, screen_origin=(ox, oy))
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.show()
            self.raise_()
            self._append_log(f"Kalibrasyon hatası: {e}")
            QMessageBox.critical(self, f"{tr('Kalibrasyon hatası')} | {CREDIT}", localize(str(e)))
            return
        finally:
            if grabber:
                try:
                    grabber.close()
                except Exception:
                    pass
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

        self.settings.profile = profile.name
        save_settings(self.settings)
        self._refresh_profiles()
        idx = self.profile_combo.findData(profile.name)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.show()
        self.raise_()
        self.activateWindow()

        if report["ok"]:
            msg = (f"Kalibrasyon tamam.\nProfil: {profile.name}\n"
                   f"Ortalama güven: {report['mean_conf']:.2f}\n"
                   f"Önizleme: {PROFILES_DIR / profile.name / 'preview.png'}")
            self._append_log(msg.replace("\n", " | "))
            QMessageBox.information(self, f"{tr('Kalibrasyon OK')} | {CREDIT}", localize(msg))
        else:
            bad = "\n".join(str(m) for m in report["mismatches"][:8])
            msg = (f"Kalibrasyon kaydedildi ancak doğrulama hatalı.\n"
                   f"Hatalı kare sayısı: {len(report['mismatches'])}\n{bad}\n\n"
                   "Tahta başlangıç diziliminde ve tam görünür olmalı. Tekrar dene.")
            self._append_log(f"Kalibrasyon doğrulama hatası: {len(report['mismatches'])} kare.")
            QMessageBox.warning(self, f"{tr('Kalibrasyon uyarısı')} | {CREDIT}", localize(msg))

    # ------------------------------------------------------------------
    # engine detection
    # ------------------------------------------------------------------
    def ensure_engine_clicked(self) -> None:
        if self.worker is not None or (self.provisioner and self.provisioner.isRunning()):
            return
        self._start_provisioner(after_start=False)

    def _start_provisioner(self, after_start: bool) -> None:
        self._append_log("Stockfish denetleniyor; gerekirse resmi sürüm indirilecek…")
        self.btn_start.setEnabled(False)
        self.btn_engine.setEnabled(False)
        self.provisioner = EngineProvisioner()
        self._engine_result = None
        self._engine_failure = ""
        self._after_download_start = after_start
        self._provision_cancelled = False
        self._set_running(True)
        self._set_state("Motor hazırlanıyor", busy=True)
        self.message_label.setText(localize("Stockfish denetleniyor; gerekirse indirme başlayacak."))
        self._mirror_mini_message()
        self.provisioner.sig_log.connect(self._append_log)
        self.provisioner.sig_done.connect(self._store_engine_result)
        self.provisioner.sig_fail.connect(self._store_engine_failure)
        self.provisioner.finished.connect(self._on_provisioner_finished)
        self.provisioner.start()

    def _store_engine_result(self, path: str) -> None:
        self._engine_result = path

    def _store_engine_failure(self, message: str) -> None:
        self._engine_failure = message

    def _on_provisioner_finished(self) -> None:
        cancelled = self._provision_cancelled
        if self.provisioner:
            self.provisioner.deleteLater()
        self.provisioner = None
        if self._closing:
            return
        if cancelled:
            self._set_running(False)
            self._set_state("İptal edildi", tone=GOLD)
            self.message_label.setText(localize("Motor hazırlama iptal edildi."))
            self._mirror_mini_message()
            return
        if self._engine_result:
            self._on_engine_ready(self._engine_result, self._after_download_start)
        else:
            self._on_engine_fail(self._engine_failure or "Motor hazırlama iptal edildi.")

    def _on_engine_ready(self, path: str, after_start: bool) -> None:
        self.engine_path = path
        self.settings.engine_path = path
        save_settings(self.settings)
        self._set_engine_label(path)
        self._append_log(f"Motor hazır: {path}")
        self.btn_engine.setEnabled(True)
        self._set_running(False)
        self._set_state("Hazır")
        self.message_label.setText(localize("Stockfish hazır. Oturumu başlatabilirsin."))
        self._mirror_mini_message()
        if after_start:
            self._start_worker()

    def _on_engine_fail(self, msg: str) -> None:
        self._append_log(f"Motor indirilemedi: {msg}")
        self.btn_engine.setEnabled(True)
        self._set_running(False)
        self._set_state("Motor hatası", tone="#ff9b99")
        self.message_label.setText(localize(f"Motor hazırlanamadı: {msg}"))
        self._mirror_mini_message()
        QMessageBox.critical(self, f"{tr('Motor hatası')} | {CREDIT}",
                             localize(f"Stockfish indirilemedi:\n{msg}\n\n"
                                      "engines/ klasörüne stockfish.exe koyup 'Motoru denetle / indir' kullan."))

    # ------------------------------------------------------------------
    # run control
    # ------------------------------------------------------------------
    def start_bot(self) -> None:
        if self._closing:
            return
        if self.worker is not None or (self.provisioner and self.provisioner.isRunning()):
            return
        self._save_settings_from_ui()
        if not self.settings.profile:
            QMessageBox.warning(self, f"{tr('Profil')} | {CREDIT}", tr("Önce tahtayı kalibre et."))
            return
        if not (PROFILES_DIR / self.settings.profile / "profile.json").exists():
            QMessageBox.warning(self, f"{tr('Profil')} | {CREDIT}", tr("Seçili profil bulunamadı; yeniden kalibre et."))
            return
        if not self.engine_path or not Path(self.engine_path).exists():
            local = find_local_engine(ENGINES_DIR)
            if local:
                self.engine_path = str(local)
                self.settings.engine_path = self.engine_path
            else:
                self._start_provisioner(after_start=True)
                return
        self._start_worker()

    def _start_worker(self) -> None:
        try:
            profile = load_profile(self.settings.profile)
        except Exception as e:
            QMessageBox.critical(self, f"{tr('Profil')} | {CREDIT}", localize(f"Profil yüklenemedi: {e}"))
            return
        self.active_profile = profile
        self._orientation_ready = self.settings.board_color != "auto"
        if self._orientation_ready:
            self._detected_color = self.settings.board_color
            self._set_profile_orientation(self._detected_color)
        autoplay_blocked = not self.settings.suggest_only and not self._ensure_panel_clear()
        if autoplay_blocked:
            self._on_autoplay_toggled(False)
        elif not self.settings.suggest_only:
            self._panel_obstructed = False
        self._worker_stopping = False
        self._terminal_error = ""
        self._pending_autoplay = None
        self.fen_edit.clear()
        self.board_preview.set_position("", self._detected_color)
        self._clear_analysis()
        if self.settings.show_overlay:
            try:
                self._make_overlay()
            except Exception as e:
                self._append_log(f"Overlay kurulamadı: {e}")
                self.overlay = None
        initial_fen = ""
        initial_color = ""
        if self._resume_state and self._resume_state[:2] == (self.settings.profile, self.settings.board_color):
            saved_color, saved_fen = self._resume_state[2:]
            if saved_color in ("white", "black") and (self.settings.board_color == "auto" or
                                                       saved_color == self.settings.board_color):
                initial_color, initial_fen = saved_color, saved_fen
        self.worker = BotWorker(replace(self.settings), initial_fen=initial_fen, initial_color=initial_color)
        self._set_running(True)
        self.worker.sig_log.connect(self._append_log)
        self.worker.sig_status.connect(self._on_status)
        self.worker.sig_best.connect(self._on_best)
        self.worker.sig_error.connect(self._on_error)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()
        self._set_state("Başlıyor" if self._orientation_ready else "Yön aranıyor",
                        busy=self._orientation_ready, tone=ACCENT if self._orientation_ready else "#82918c")
        self._refresh_session_summary()
        if not self._orientation_ready:
            self.message_label.setText(localize("Alttaki taşların rengi algılanıyor; yön doğrulanınca takip başlayacak."))
            self.mini_panel.set_status({"orientation_ready": False, "message": self.message_label.text()})
        elif self.settings.suggest_only:
            self.message_label.setText(localize("Sadece öneri: fare kapalı. Hamleleri oynatmak için Otomatik oynat anahtarını aç."))
            self._mirror_mini_message()
        if autoplay_blocked:
            self._show_panel_obstruction()
        self._append_log("Otomasyon başlatıldı.")

    def stop_bot(self) -> None:
        if self.provisioner and self.provisioner.isRunning():
            self._provision_cancelled = True
            self.provisioner.requestInterruption()
            self._after_download_start = False
            self._set_state("İptal ediliyor", busy=True, tone=GOLD)
            self.message_label.setText(localize("Motor hazırlama işlemi kapatılıyor…"))
            self.btn_stop.setEnabled(False)
            self.mini_panel.set_running(True, stopping=True)
            self._mirror_mini_message()
            return
        if self.worker is None:
            return
        self._worker_stopping = True
        self.worker.stop()
        self._set_state("Durduruluyor", busy=True, tone=GOLD)
        self.message_label.setText(localize("Motor ve ekran yakalama kapatılıyor…"))
        if self.overlay:
            self.overlay.clear_arrow()
        self.btn_stop.setEnabled(False)
        self.mini_panel.set_running(True, stopping=True)
        self._mirror_mini_message()

    def _on_worker_finished(self) -> None:
        self._append_log("Otomasyon durdu.")
        if self.worker:
            self.worker.deleteLater()
        self.worker = None
        self._pending_autoplay = None
        self._worker_stopping = False
        self._set_running(False)
        self._on_best({"move": ""})
        self._set_state("Hata" if self._terminal_error else "Durdu",
                        tone="#ff9b99" if self._terminal_error else ACCENT)
        message = self._terminal_error or "Oturum durdu. Son konum korundu."
        self.message_label.setText(localize(message))
        self.message_label.setToolTip(localize(message))
        self._turn_context = ("", False, False)
        self._render_turn()
        self.mini_panel.set_status({"turn": "", "message": message})
        self.btn_sync_me.setEnabled(False)
        self.btn_sync_them.setEnabled(False)
        if self.overlay:
            self.overlay.clear_arrow()
            self.overlay.close()
            self.overlay.deleteLater()
            self.overlay = None

    def _set_running(self, running: bool) -> None:
        self.btn_start.setEnabled(not running and not self._closing)
        self.btn_stop.setEnabled(running and not self._closing)
        self.mini_panel.set_running(running, stopping=self._closing)
        self.autoplay_check.setEnabled(not self._closing)
        for w in self._config_widgets:
            w.setEnabled(not running)
        if not running:
            self.btn_sync_me.setEnabled(False)
            self.btn_sync_them.setEnabled(False)
            self._update_mode_desc()
        else:
            self.elo_spin.setEnabled(False)
            self.max_time_spin.setEnabled(False)

    def _request_sync(self, our_turn: bool) -> None:
        if self.worker is not None:
            self.worker.request_sync(our_turn)

    # ------------------------------------------------------------------
    # worker signals
    # ------------------------------------------------------------------
    def _set_profile_orientation(self, color: str) -> None:
        if self.active_profile is not None:
            setter = getattr(self.active_profile, "set_orientation", None)
            if setter:
                setter(color)
            else:
                self.active_profile.color_at_bottom = color

    def _apply_worker_context(self, payload: dict) -> None:
        color = str(payload.get("board_color", ""))
        old_color, old_ready = self._detected_color, self._orientation_ready
        if payload.get("orientation_ready") is not False and color in ("white", "black"):
            self._detected_color = color
        if "orientation_ready" in payload:
            if not payload["orientation_ready"]:
                self._orientation_ready = False
            else:
                self._orientation_ready = color in ("white", "black")
        if "suggest_only" in payload:
            enabled = not bool(payload["suggest_only"])
            if self._pending_autoplay is None or self._pending_autoplay == enabled:
                self._pending_autoplay = None
                self.settings.suggest_only = not enabled
                self._sync_autoplay_controls(enabled)
        if self._orientation_ready:
            self._set_profile_orientation(self._detected_color)
        if old_color != self._detected_color or old_ready != self._orientation_ready:
            self._clear_analysis()
            self.board_preview.set_position("", self._detected_color)
            self.fen_edit.clear()
        if not self._orientation_ready:
            self._clear_analysis()
            self.fen_edit.clear()
            self.board_preview.set_position("", self._detected_color)
            self._set_state("Yön aranıyor", tone="#82918c")
        self._refresh_session_summary()

    def _clear_analysis(self) -> None:
        self.last_best = None
        self.best_label.setText("—")
        self.score_label.setText(tr("Analiz bekleniyor"))
        self.analysis_hint.setText(tr("Yeni konumda öneri burada görünür."))
        self.analysis_hint.setToolTip("")
        self.pv_label.setText(tr("Yeni analiz bekleniyor"))
        self.board_preview.set_move()
        self.mini_panel.set_best({"move": "", "orientation_ready": self._orientation_ready})
        if self.overlay:
            self.overlay.clear_arrow()

    def _on_status(self, st: dict) -> None:
        if self._worker_stopping or self._closing:
            return
        self._apply_worker_context(st)
        st = dict(st, suggest_only=self.settings.suggest_only, orientation_ready=self._orientation_ready)
        if self._panel_obstructed:
            st["message"] = _PANEL_OBSTRUCTION
        state = str(st.get("state", ""))
        display = {"analiz": "Analiz", "izliyor": "Takipte", "hazır": "Hazır",
                   "öneri": "Öneri hazır",
                   "senkron": "Sıra doğrulandı", "hata": "Okuma sorunu", "bitti": "Oyun bitti",
                    "toparlanıyor": "Otomatik toparlama", "sıra aranıyor": "Sıra belirleniyor",
                    "renk aranıyor": "Yön aranıyor",
                    "hamle bekleniyor": "Hamle bekleniyor",
                   "bekliyor": "Bekliyor", "terfi": "Terfi seçimi"}.get(state, state.capitalize() or "Hazır")
        needs_attention = state in ("toparlanıyor", "sıra aranıyor", "renk aranıyor", "hamle bekleniyor", "hata", "terfi")
        self._set_state(display, busy=state in ("analiz", "toparlanıyor", "sıra aranıyor", "renk aranıyor"),
                        tone=GOLD if needs_attention else ACCENT)
        if not self._orientation_ready:
            self._set_state("Yön aranıyor", tone="#82918c")
        elif self.settings.suggest_only and state in ("öneri", "bekliyor", "hazır"):
            self._set_state("Sadece öneri", tone="#82918c")
        self.mini_panel.set_status(st)
        message = str(st.get("message", ""))
        self.message_label.setText(localize(message or "Tahta takip ediliyor."))
        self.message_label.setToolTip(localize(message))
        self._turn_context = (str(st.get("turn", "")), st.get("tracking_ready") is False,
                              bool(st.get("our_turn")))
        self._render_turn()
        conf = float(st.get("confidence") or 0.0)
        self.conf_label.setValue(max(0, min(100, round(conf * 100))))
        fen = str(st.get("fen", "")) if self._orientation_ready else ""
        if fen != self.fen_edit.text():
            self.board_preview.set_position(fen, self._detected_color)
        self.fen_edit.setText(fen)
        if fen and st.get("tracking_ready") and self._orientation_ready:
            self._resume_state = (self.settings.profile, self.settings.board_color, self._detected_color, fen)
        if st.get("engine"):
            self.engine_label.setText(str(st.get("engine")))
            self.rail_engine_note.setText(str(st.get("engine")))
        sync_needed = self.worker is not None and self._orientation_ready
        self.btn_sync_me.setEnabled(sync_needed)
        self.btn_sync_them.setEnabled(sync_needed)
        if st.get("game_over") and st.get("result"):
            self.message_label.setText(localize(f"Oyun bitti — {st['result']}"))

    def _render_turn(self) -> None:
        if self._turn_context is None:
            self.turn_label.setText(tr("Başlangıç dizilimi"))
            return
        source, unverified, ours = self._turn_context
        if not source and self.worker is None:
            self.turn_label.setText("—")
            return
        turn = localize(tr(source))
        if turn:
            turn += (tr(" — son doğrulanan") if unverified else
                     " — " + tr("senin sıran" if ours else "rakip"))
        self.turn_label.setText((turn or "—") if self._orientation_ready else tr("Yön algılanıyor…"))

    def _on_best(self, d: dict) -> None:
        if (self._worker_stopping or self._closing) and d.get("move"):
            return
        d = dict(d)
        best_color = str(d.get("board_color", ""))
        if (not self._orientation_ready or self._pending_autoplay is not None or
                d.get("orientation_ready") is False or
                ("suggest_only" in d and bool(d["suggest_only"]) != self.settings.suggest_only) or
                (best_color in ("white", "black") and best_color != self._detected_color)):
            d["move"] = ""
        d["orientation_ready"] = self._orientation_ready
        d["suggest_only"] = self.settings.suggest_only
        d["explanation"] = explain_move(str(d.get("fen") or ""), str(d.get("move") or ""))
        self.mini_panel.set_best(d)
        move = str(d.get("move", ""))
        if not move:
            self._clear_analysis()
            return
        self.last_best = d
        fen = str(d.get("fen", ""))
        if fen:
            self.board_preview.set_position(fen, self._detected_color)
        self.board_preview.set_move(move, self.arrow_color.currentData())
        san = str(d.get("san", ""))
        score = str(d.get("score", ""))
        self.best_label.setText(san or move)
        self.score_label.setText(score or "—")
        self.analysis_hint.setText(d["explanation"] or f"{move[:2]} → {move[2:4]}")
        self.analysis_hint.setToolTip(d["explanation"])
        self.pv_label.setText(str(d.get("pv", "")) or "—")
        if self.overlay and self.show_overlay.isChecked():
            self.overlay.show_arrow(move, score, san)

    def _on_overlay_toggled(self, on: bool) -> None:
        if not on:
            if self.overlay:
                self.overlay.clear_arrow()
                self.overlay.close()
                self.overlay.deleteLater()
                self.overlay = None
            return
        if self.overlay is None and self.worker is not None and self.active_profile is not None:
            try:
                self._make_overlay()
                if self.overlay and self.last_best and self._orientation_ready:
                    self.overlay.show_arrow(str(self.last_best.get("move", "")),
                                            str(self.last_best.get("score", "")),
                                            str(self.last_best.get("san", "")))
            except Exception as e:
                self._append_log(f"Overlay kurulamadı: {e}")

    def _on_log(self, line: str) -> None:
        self._append_log(line)

    def _append_log(self, line: str) -> None:
        self._log_sources.append(line)
        sb = self.log.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 8
        self.log.appendPlainText(localize(line))
        if at_end:
            sb.setValue(sb.maximum())
        self._refresh_log_count()

    def _retranslate_log(self) -> None:
        scroll = self.log.verticalScrollBar()
        position, maximum = scroll.value(), scroll.maximum()
        self.log.setPlainText("\n".join(localize(line) for line in self._log_sources))
        scroll.setValue(scroll.maximum() if position >= maximum - 8 else position)
        self._refresh_log_count()

    def _clear_log(self) -> None:
        self._log_sources.clear()
        self.log.clear()

    def _on_error(self, msg: str) -> None:
        self._append_log(f"HATA: {msg}")
        if self.worker is not None:
            self._terminal_error = msg
        if self._worker_stopping or self._closing:
            return
        self.message_label.setText(localize(msg))
        self.message_label.setToolTip(localize(msg))
        self._mirror_mini_message()
        self._set_state("Hata", tone="#ff9b99")
        self.toast.notify(localize(msg))
        if "Motor başlatılamadı" in msg:
            self._append_log("İpucu: 'Motoru denetle / indir' ile bu CPU'ya uygun Stockfish indir.")

    # ------------------------------------------------------------------
    # hotkeys
    # ------------------------------------------------------------------
    def _setup_hotkeys(self) -> None:
        self.hotkey_bridge = HotkeyBridge()
        self.hotkey_bridge.toggle.connect(self._hotkey_toggle)
        self.hotkey_bridge.stop.connect(self.stop_bot)
        self._hotkey_listener = start_hotkeys(self.hotkey_bridge)
        if self._hotkey_listener is None:
            self._append_log("Global hotkey başlatılamadı (F8/F10 yok).")

    def _hotkey_toggle(self) -> None:
        preparing = self.provisioner is not None and self.provisioner.isRunning()
        if self.worker is None and not preparing:
            self.start_bot()
        else:
            self.stop_bot()

    # ------------------------------------------------------------------
    # shutdown
    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:
        self._closing = True
        if self.worker is not None:
            self._worker_stopping = True
            self.worker.stop()
        if self.provisioner is not None and self.provisioner.isRunning():
            self.provisioner.requestInterruption()
        running = ((self.worker is not None and self.worker.isRunning()) or
                   (self.provisioner is not None and self.provisioner.isRunning()))
        if running:
            self.btn_start.setEnabled(False)
            self.btn_stop.setEnabled(False)
            self.mini_panel.set_running(True, stopping=True)
            self._set_state("Kapanıyor", busy=True, tone=GOLD)
            self.message_label.setText(localize("Motor ve ekran yakalama kapatılıyor…"))
            if self.overlay:
                self.overlay.clear_arrow()
            event.ignore()
            QTimer.singleShot(100, self.close)
            return
        try:
            if self._hotkey_listener is not None:
                self._hotkey_listener.stop()
        except Exception:
            pass
        if self.overlay:
            self.overlay.close()
        try:
            self._save_settings_from_ui()
        except Exception:
            pass
        event.accept()

    def _on_pin_toggled(self, checked: bool) -> None:
        geometry = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.setGeometry(geometry)
        self.show()
        self.settings.always_on_top = checked
        if hasattr(self, "mini_panel"):
            self.mini_panel.set_pinned(checked)
        save_settings(self.settings)

    def _apply_overlay_style(self, *_args) -> None:
        if self.overlay:
            self.overlay.set_animations_enabled(self.motion_check.isChecked())
            self.overlay.set_style(self.arrow_color.currentData() or "#43e6ac",
                                   self.arrow_width.value(), self.arrow_opacity.value(),
                                   self.highlight_check.isChecked())
        if hasattr(self, "arrow_sample"):
            self.arrow_sample.set_style(self.arrow_color.currentData() or "#43e6ac",
                                        self.arrow_width.value(), self.arrow_opacity.value(),
                                        self.highlight_check.isChecked())
        if hasattr(self, "board_preview") and self.last_best and self._orientation_ready:
            self.board_preview.set_move(str(self.last_best.get("move", "")),
                                        self.arrow_color.currentData())

    def _make_overlay(self) -> None:
        if self.active_profile is None or self.overlay is not None:
            return
        overlay = ArrowOverlay(self.active_profile)
        if not overlay.capture_safe:
            overlay.close()
            overlay.deleteLater()
            if not self._overlay_notice_shown:
                self._append_log("Ekran oku bu Windows sürümünde yakalamadan ayrılamadı. "
                                 "Hamle, uygulamadaki tahta önizlemesinde gösteriliyor.")
                self._overlay_notice_shown = True
            return
        self.overlay = overlay
        self._apply_overlay_style()

    def _set_state(self, text: str, *, busy=False, tone=ACCENT) -> None:
        self._state_source, self._state_busy, self._state_tone = text, busy, tone
        self.state_label.setText(localize(tr(text)))
        self.state_label.set_activity(busy, tone)
        if hasattr(self, "mini_panel"):
            self.mini_panel.set_state(text, busy=busy, tone=tone)

    def _mirror_mini_message(self) -> None:
        self.mini_panel.set_status({"message": self.message_label.text()})

    def _on_page_changed(self, index: int) -> None:
        title, subtitle = PAGE_TITLES[index]
        self.page_eyebrow.setText(f"STUDIO  /  {index + 1:02}")
        self.page_title.setText(tr(title))
        self.page_subtitle.setText(tr(subtitle))
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)

    def _refresh_session_summary(self, *_args) -> None:
        if not hasattr(self, "session_label"):
            return
        profile = str(self.profile_combo.currentData() or "")
        selected = str(self.color_combo.currentData() or "auto")
        context = (profile, selected)
        if self.worker is None and self._preview_context != context:
            self._preview_context = context
            self._orientation_ready = selected in ("white", "black")
            if self._orientation_ready:
                self._detected_color = selected
            self.fen_edit.clear()
            self._clear_analysis()
        if selected == "auto":
            color = (tr("Otomatik · {color} altta", color=tr(COLORS[self._detected_color])) if self._orientation_ready else
                     tr("Otomatik · yön bekleniyor"))
        else:
            color = tr("{color} altta", color=tr(COLORS[selected]))
        self.profile_summary.setText(f"{profile}  ·  {color}" if profile else tr("Kalibrasyon gerekli"))
        self.profile_summary.setToolTip(self.profile_summary.text())
        kind = tr("Sadece öneri" if self.suggest_only.isChecked() else "Otomatik oynatma")
        self.session_label.setText(kind if profile else tr("Önce tahtanı tanıt"))
        mode = str(self.mode_combo.currentData() or "default")
        self.mode_caption.setText(f"{tr(MODES.get(mode, MODES['default'])['label'])}  ·  {kind}")
        if self.worker is None:
            self.board_preview.set_position(self.fen_edit.text(),
                                            self._detected_color)

    def _on_motion_toggled(self, enabled: bool) -> None:
        if self._loading_ui:
            return
        self.settings.ui_animations = bool(enabled)
        for widget in self.findChildren(QWidget):
            setter = getattr(widget, "set_animations_enabled", None)
            if setter:
                setter(enabled)
        if self.overlay:
            self.overlay.set_animations_enabled(enabled)
        save_settings(self.settings)

    def _copy_fen(self) -> None:
        if self.fen_edit.text():
            QApplication.clipboard().setText(self.fen_edit.text())
            self.toast.notify(localize("Konum FEN olarak kopyalandı."))
        else:
            self.toast.notify(localize("Henüz takip edilen bir konum yok."))

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log.toPlainText())
        self.toast.notify(localize("Oturum günlüğü kopyalandı."))

    def _refresh_log_count(self, *_args) -> None:
        self.log_count.setText(tr("{count} kayıt", count=self.log.document().blockCount() if self.log.toPlainText() else 0))

    def _toggle_compact(self) -> None:
        if not self._mini_mode:
            self._studio_geometry = QRect(self.normalGeometry() if self.isMaximized() else self.geometry())
            self._studio_minimum = self.minimumSize()
            if self.isMaximized():
                self.showNormal()
            self._mini_mode = True
            self.toast.hide()
            self.workspace.setCurrentWidget(self.mini_panel)
            self.setMinimumSize(300, 200)
            self.resize(340, 260)
        else:
            self._mini_mode = False
            self.workspace.setCurrentWidget(self.studio_root)
            self.setMinimumSize(self._studio_minimum or QSize(610, 520))
            if self._studio_geometry is not None:
                self.setGeometry(self._studio_geometry)
            else:
                self.resize(1100, 760)
        # Keep the restored workspace within the current monitor's available area.
        area = self.screen().availableGeometry()
        self.resize(min(self.width(), area.width()), min(self.height(), area.height()))
        self.move(max(area.left(), min(self.x(), area.right() - self.width() + 1)),
                  max(area.top(), min(self.y(), area.bottom() - self.height() + 1)))

    def _board_screen_rect(self) -> QRect | None:
        if self.active_profile is None:
            return None
        try:
            points = [physical_to_qt(float(x), float(y)) for x, y in self.active_profile.corners]
            left = math.floor(min(p.x() for p in points))
            top = math.floor(min(p.y() for p in points))
            right = math.ceil(max(p.x() for p in points))
            bottom = math.ceil(max(p.y() for p in points))
            return QRect(left, top, right - left + 1, bottom - top + 1).adjusted(-6, -6, 6, 6)
        except (AttributeError, TypeError, ValueError):
            return None

    def _ensure_panel_clear(self) -> bool:
        """Move an obstructing panel beside the board before allowing autoplay."""
        board = self._board_screen_rect()
        if board is None:
            return False
        if not self.frameGeometry().intersects(board):
            return True
        if not self._mini_mode:
            self._toggle_compact()
            QApplication.processEvents()
        current = self.frameGeometry()
        if not current.intersects(board):
            return True
        width, height = current.width(), current.height()
        candidates = []
        for screen in QGuiApplication.screens():
            area = screen.availableGeometry()
            if area.width() < width or area.height() < height:
                continue
            last_x, last_y = area.right() - width + 1, area.bottom() - height + 1
            xs = (area.left(), last_x, board.left() - width - 8, board.right() + 9, current.x())
            ys = (area.top(), last_y, board.top() - height - 8, board.bottom() + 9, current.y())
            for x in xs:
                for y in ys:
                    candidate = QRect(max(area.left(), min(x, last_x)),
                                      max(area.top(), min(y, last_y)), width, height)
                    if area.contains(candidate) and not candidate.intersects(board):
                        candidates.append(candidate)
        if not candidates:
            return False
        target = min(candidates, key=lambda rect: abs(rect.x() - current.x()) + abs(rect.y() - current.y()))
        self.move(target.topLeft())
        QApplication.processEvents()
        return not self.frameGeometry().intersects(board)

    def _show_panel_obstruction(self) -> None:
        self._panel_obstructed = True
        message = _PANEL_OBSTRUCTION
        self.message_label.setText(localize(message))
        self.message_label.setToolTip(localize(message))
        self._mirror_mini_message()
        self.toast.notify(localize(message))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not hasattr(self, "sidebar"):
            return
        if self._mini_mode:
            return
        compact = self.width() < 940
        if compact != self._rail_compact:
            self._rail_compact = compact
            self.sidebar.setFixedWidth(76 if compact else 184)
            for widget in (self.brand_name, self.nav_caption, self.rail_engine, self.rail_engine_note):
                widget.setVisible(not compact)
            for button in self.nav_buttons + [self.compact_button]:
                button.set_compact(compact)
        self.session_label.setVisible(self.width() >= 850)
        self.toast.reposition()
