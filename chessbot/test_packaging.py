# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Regression tests for persistent paths in installed Windows releases."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import config


class ReleasePathTests(unittest.TestCase):
    def test_source_keeps_existing_project_preferences(self):
        with patch.dict(os.environ, {"CHESS_ASSIST_DATA_DIR": ""}), \
                patch.object(sys, "frozen", False, create=True):
            self.assertEqual(config.runtime_data_root(), config.ROOT)

    def test_frozen_release_uses_local_appdata(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {"CHESS_ASSIST_DATA_DIR": "", "LOCALAPPDATA": folder}), \
                patch.object(sys, "frozen", True, create=True):
            self.assertEqual(config.runtime_data_root(), Path(folder) / "ChessAssistStudio")
            self.assertNotEqual(config.runtime_data_root(), config.ROOT)

    def test_explicit_data_folder_overrides_source_and_frozen_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            for frozen in (False, True):
                with self.subTest(frozen=frozen), \
                        patch.dict(os.environ, {"CHESS_ASSIST_DATA_DIR": folder}), \
                        patch.object(sys, "frozen", frozen, create=True):
                    self.assertEqual(config.runtime_data_root(), Path(folder).resolve())

    def test_frozen_fallback_does_not_depend_on_current_directory(self):
        with patch.dict(os.environ, {"CHESS_ASSIST_DATA_DIR": "", "LOCALAPPDATA": ""}), \
                patch.object(sys, "frozen", True, create=True):
            self.assertEqual(config.runtime_data_root(),
                             Path.home() / "AppData" / "Local" / "ChessAssistStudio")


if __name__ == "__main__":
    unittest.main()
