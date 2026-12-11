# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Render the real Studio UI with a labeled, synthetic chess position.

Run: python -m chessbot.design_preview. No live capture, engine or mouse input.
Install Pillow for this optional GIF export: python -m pip install Pillow.
"""
from __future__ import annotations

import time
from unittest.mock import patch

import chess
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication


def main() -> None:
    app = QApplication.instance() or QApplication([])
    from PIL import Image
    from . import gui
    from .config import ROOT, Settings
    from .branding import APP_NAME, CREDIT

    output = ROOT / "outputs"
    output.mkdir(exist_ok=True)

    def tick(seconds=0.075):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(0.004)

    def frame(window):
        image = window.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        image = image.scaledToWidth(960, Qt.TransformationMode.SmoothTransformation)
        pixels = image.bits().asstring(image.sizeInBytes())
        picture = Image.frombytes("RGBA", (image.width(), image.height()), pixels,
                                  "raw", "RGBA", image.bytesPerLine())
        return picture.convert("RGB")

    settings = Settings(profile="Design preview", board_color="white", suggest_only=True, language="en")
    with patch.object(gui, "load_settings", return_value=settings), \
            patch.object(gui, "save_settings"), \
            patch.object(gui, "list_profiles", return_value=["Design preview"]), \
            patch.object(gui.MainWindow, "_setup_hotkeys", lambda self: None):
        w = gui.MainWindow()
        w.setWindowTitle(f"{APP_NAME} — Design preview | {CREDIT}")
        w.show()
        w.activateWindow()
        w.raise_()
        board = chess.Board()
        for move in ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"):
            board.push_uci(move)

        def show_position():
            w._on_status({"fen": board.fen(), "confidence": 0.94,
                          "state": "izliyor", "turn": "Beyaz", "our_turn": True,
                          "message": "Design preview · sample position"})
            w._on_best({"fen": board.fen(), "move": "b5a4", "san": "Ba4",
                        "score": "+0.27", "pv": "Ba4  Nf6  O-O  Be7"})

        show_position()
        tick(0.35)
        w.grab().save(str(output / "studio-preview.png"))
        frames = []
        for index in range(54):
            if index == 2:
                w.btn_start._animate_hover(1.0)
                w._set_state("Analiz", busy=True)
            if index == 9:
                w.tabs.setCurrentIndex(3)
            if index == 16:
                w.arrow_color.setCurrentIndex(1)
                w.highlight_check.click()
            if index == 22:
                w.tabs.setCurrentIndex(2)
            if index == 28:
                w.mode_tiles["aggressive"].click()
            if index == 33:
                w.tabs.setCurrentIndex(0)
                w.arrow_color.setCurrentIndex(0)
            if index == 39:
                board.push_uci("b5a4")
                w._on_status({"fen": board.fen(), "confidence": 0.96,
                              "state": "analiz", "turn": "Siyah",
                              "message": "Design preview · sample position"})
                w._on_best({"fen": board.fen(), "move": "g8f6", "san": "Nf6",
                            "score": "+0.19", "pv": "Nf6  O-O  Be7  Re1"})
            if index == 46:
                w._copy_fen()
                w._set_state("Takipte")
            tick(0.035)
            frames.append(frame(w))

        frames[0].save(output / "studio-animation.gif", save_all=True,
                       append_images=frames[1:], duration=80, loop=0, optimize=False)
        w.toast.hide()
        for index, filename in ((1, "studio-calibration.png"), (2, "studio-styles.png"),
                                (3, "studio-appearance.png"), (5, "studio-settings.png")):
            w.tabs.setCurrentIndex(index)
            tick(0.3)
            w.grab().save(str(output / filename))
        w.tabs.setCurrentIndex(0)
        w.resize(640, 680)
        tick(0.3)
        w.grab().save(str(output / "studio-compact.png"))
        w._toggle_compact()
        w._on_status({"fen": board.fen(), "confidence": 0.96, "state": "izliyor",
                      "turn": "siyah", "our_turn": False,
                      "message": "Design preview · automatic turn tracking"})
        tick(0.3)
        w.grab().save(str(output / "mini-preview.png"))
        w.close()
        tick(0.1)
    print(f"{CREDIT} — Saved Studio previews and animation in", output)


if __name__ == "__main__":
    main()
