# made by stk developer
from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication


def main() -> int:
    app = QApplication(sys.argv)
    # Qt establishes per-monitor V2 awareness before capture/input libraries load.
    # A preceding SetProcessDpiAwareness(2) locks Windows into V1 and makes Qt fail.
    from chessbot.gui import MainWindow
    from chessbot.branding import APP_NAME, AUTHOR, CREDIT

    app.setApplicationName("Chess Assist")
    app.setApplicationDisplayName(f"{APP_NAME} | {CREDIT}")
    app.setOrganizationName("chess-assist")
    app.setProperty("author", AUTHOR)
    app.setProperty("credit", CREDIT)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
