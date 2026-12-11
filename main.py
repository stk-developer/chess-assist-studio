# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication


def main() -> int:
    app = QApplication(sys.argv)
    # Qt establishes per-monitor V2 awareness before capture/input libraries load.
    # A preceding SetProcessDpiAwareness(2) locks Windows into V1 and makes Qt fail.
    from chessbot.branding import APP_NAME, AUTHOR, CREDIT, VERSION

    app.setApplicationName("Chess Assist")
    app.setApplicationVersion(VERSION)
    app.setApplicationDisplayName(f"{APP_NAME} | {CREDIT}")
    app.setOrganizationName("chess-assist")
    app.setProperty("author", AUTHOR)
    app.setProperty("credit", CREDIT)
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-test":
        from chessbot.release_smoke import run
        return run(app, Path(sys.argv[2]))
    from chessbot.gui import MainWindow
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
