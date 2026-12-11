# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Chess Assist — screen-vision auto player for browser chess boards.

Package layout:
  config       paths, settings, mode metadata
  engine_setup Stockfish discovery / automatic download
  engine       UCI session wrapper + style-aware move selection
  vision       board capture, calibration templates, square classifier
  tracking     legal-move state machine (vision -> chess.Board)
  automation   square -> screen mapping, humanised mouse drag, promotion picker
  bot          worker thread: capture loop + engine + autoplay
  gui          PyQt6 main window, calibration wizard, click-through overlay
  selftest     synthetic-board verification of vision + tracking + engine
"""

__version__ = "1.0.0"

from .branding import AUTHOR as __author__
