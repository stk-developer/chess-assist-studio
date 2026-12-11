# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Exercise the packaged UI using isolated data and no live game or mouse input."""
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from pathlib import Path
from unittest.mock import patch


def run(app, report_path: Path) -> int:
    """Write a machine-readable report; opt in with --smoke-test REPORT.json."""
    report = {"passed": False, "frozen": bool(getattr(sys, "frozen", False))}
    window = None
    try:
        if not os.environ.get("CHESS_ASSIST_DATA_DIR"):
            raise RuntimeError("Smoke testing requires an isolated CHESS_ASSIST_DATA_DIR.")
        import chess
        from PyQt6.QtCore import QRect
        from . import config, gui
        from .branding import CREDIT, VERSION
        from .i18n import LANGUAGES, _load_catalog, tr
        from .runtime_i18n import localize
        from .move_text import explain_move

        report.update(version=VERSION, data_directory=str(config.DATA_ROOT),
                      resource_directory=str(config.ROOT))
        if config.CONFIG_PATH.exists():
            raise RuntimeError("Use a fresh data directory for the release smoke test.")
        with patch.object(gui.MainWindow, "_setup_hotkeys", lambda self: None):
            window = gui.MainWindow()
        assert window.settings.language == "en"
        assert window.btn_start.text() == "Start"
        assert window.tabs.count() == 6
        assert len(config.MODE_ORDER) == 12
        window.show()
        window.motion_check.setChecked(False)
        app.processEvents()
        languages = []
        fen = chess.STARTING_FEN
        for code in LANGUAGES:
            if code != "tr":
                assert len(_load_catalog(code)) >= 200, (code, "missing packaged catalog")
            window.language_combo.setCurrentIndex(window.language_combo.findData(code))
            app.processEvents()
            assert config.load_settings().language == code
            window._on_status({"fen": fen, "confidence": 0.95, "state": "izliyor",
                               "orientation_ready": True, "board_color": "white",
                               "tracking_ready": True, "turn": "beyaz", "our_turn": True})
            window._on_best({"fen": fen, "move": "e2e4", "san": "e4", "score": "+0.25"})
            assert window.analysis_hint.text() == explain_move(fen, "e2e4", language=code)
            assert window.mini_panel.explanation_label.text() == window.analysis_hint.text()
            assert "3" in localize("Kaçırılan 3 yarım hamle otomatik eşleştirildi.", language=code)
            window.resize(610, 520)
            app.processEvents()
            for page in range(6):
                window.tabs.setCurrentIndex(page)
                app.processEvents()
                scroll = window.tabs.currentWidget()
                assert scroll.widget().width() <= scroll.viewport().width(), (code, page, "page clips")
                for control in (window.btn_start, window.btn_stop, window.credit_label):
                    bounds = QRect(control.mapTo(window, control.rect().topLeft()), control.size())
                    assert window.rect().contains(bounds), (code, page, control.objectName())
            assert window.page_title.text() == tr("Ayarlar")
            assert window.credit_label.text() == CREDIT
            window._toggle_compact()
            window.resize(300, 200)
            app.processEvents()
            for control in (window.mini_panel.btn_start, window.mini_panel.btn_stop,
                            window.mini_panel.autoplay_check, window.mini_panel.credit_label):
                assert control.isVisible(), (code, control.objectName())
                bounds = QRect(control.mapTo(window, control.rect().topLeft()), control.size())
                assert window.rect().contains(bounds), (code, control.objectName())
            window._toggle_compact()
            languages.append(code)
        window.language_combo.setCurrentIndex(window.language_combo.findData("en"))
        window.tabs.setCurrentIndex(0)
        app.processEvents()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        assert window.grab().save(str(report_path.with_suffix(".png")))
        window.close()
        window = None
        app.processEvents()
        with patch.object(gui.MainWindow, "_setup_hotkeys", lambda self: None):
            reopened = gui.MainWindow()
        try:
            assert reopened.settings.language == "en"
            assert reopened.btn_start.text() == "Start"
        finally:
            reopened.close()
            app.processEvents()
        import cv2
        from .boardutil import placement_from_board
        from .selftest import render_screen
        from .vision import create_profile
        image_board = chess.Board()
        image, corners = render_screen(image_board)
        profile, calibration = create_profile("release_smoke", image, corners, "white",
                                              log=lambda _: None)
        assert calibration["ok"], calibration
        assert profile.read_image(image).chars == placement_from_board(image_board)
        build_information = cv2.getBuildInformation()
        extension_path = Path(getattr(cv2, "_native", cv2).__file__).resolve()
        if report["frozen"]:
            assert extension_path.is_relative_to(Path(sys._MEIPASS).resolve()), extension_path
            assert re.search(r"^\s*Intel IPP:\s+NO\s*$", build_information, re.MULTILINE)
            assert not any(name in build_information.lower() for name in ("ippicv", "ippiw", "ipphal"))
        report["image_processing"] = {"opencv_version": cv2.__version__,
                                      "extension_path": str(extension_path),
                                      "calibration_and_png_roundtrip": True,
                                      "intel_ipp": not bool(re.search(
                                          r"^\s*Intel IPP:\s+NO\s*$", build_information, re.MULTILINE))}
        engine_path = os.environ.get("CHESS_ASSIST_SMOKE_ENGINE")
        if engine_path:
            from .engine import Stockfish
            engine = Stockfish(engine_path, threads=2, hash_mb=32, max_time=1)
            try:
                engine_name = engine.start()
                moves = {}
                for mode in config.MODE_ORDER:
                    board = chess.Board()
                    result = engine.analyse(board, mode, human_elo=1500)
                    assert result.move in board.legal_moves, mode
                    moves[mode] = result.move.uci()
                report["engine"] = {"name": engine_name, "legal_moves_by_mode": moves}
            finally:
                engine.close()
        report.update(passed=True, languages=languages, page_count=6, mode_count=12,
                      studio_size=[610, 520], mini_size=[300, 200],
                      settings_persisted=True, credit=CREDIT, global_hotkeys=False,
                      live_capture=False, mouse_automation=False)
    except Exception:
        report["error"] = traceback.format_exc()
    finally:
        if window is not None:
            window.close()
            app.processEvents()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return 0 if report["passed"] else 1
