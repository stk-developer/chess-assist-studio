# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Language settings, catalog integrity and runtime message regressions."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from string import Formatter
from unittest.mock import patch

from . import config
from .i18n import LANGUAGES, get_language, normalize_language, set_language, tr
from .runtime_i18n import localize, source_text


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.previous_language = get_language()
        self.addCleanup(set_language, self.previous_language)

    def test_english_default_and_existing_settings_migration(self):
        self.assertEqual(config.Settings().language, "en")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps({"profile": "local", "mode": "max", "board_color": "auto",
                                        "suggest_only": False, "max_think_seconds": 3.0}), "utf-8")
            with patch.object(config, "CONFIG_PATH", path):
                settings = config.load_settings()
            self.assertEqual(settings.language, "en")
            self.assertEqual((settings.profile, settings.mode, settings.board_color,
                              settings.suggest_only, settings.max_think_seconds),
                             ("local", "max", "auto", False, 3.0))

    def test_supported_languages_persist_and_invalid_values_fall_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            with patch.object(config, "CONFIG_PATH", path):
                for language in LANGUAGES:
                    config.save_settings(config.Settings(language=language, mode="max"))
                    restored = config.load_settings()
                    self.assertEqual(restored.language, language)
                    self.assertEqual(restored.mode, "max")
                for invalid in ("unknown", "", None, [], 123):
                    path.write_text(json.dumps({"language": invalid}), "utf-8")
                    self.assertEqual(config.load_settings().language, "en")

    def test_labels_switch_without_touching_identifiers_or_credit(self):
        for code, expected in (("en", "Start"), ("tr", "Başlat"), ("de", "Starten"),
                               ("es", "Iniciar"), ("fr", "Démarrer"), ("pt", "Iniciar")):
            set_language(code)
            self.assertEqual(tr("Başlat"), expected)
            for literal in ("made by stk developer", "e2e4", "Nxf7+", "Stockfish 19"):
                self.assertEqual(tr(literal), literal)
        self.assertEqual(normalize_language("en-US"), "en")

    def test_catalogs_have_matching_keys_and_preserve_format_fields(self):
        folder = Path(__file__).with_name("locales")
        formatter = Formatter()
        fields = lambda text: sorted(name for _, name, _, _ in formatter.parse(text) if name is not None)
        for prefix in ("", "runtime_"):
            reference = json.loads((folder / f"{prefix}en.json").read_text("utf-8"))
            self.assertTrue(reference)
            for code in ("en", "de", "es", "fr", "pt"):
                catalog = json.loads((folder / f"{prefix}{code}.json").read_text("utf-8"))
                self.assertEqual(set(catalog), set(reference), (prefix, code))
                for source, target in catalog.items():
                    self.assertIsInstance(target, str)
                    self.assertTrue(target.strip(), (code, source))
                    self.assertEqual(fields(source), fields(target), (code, source))

    def test_runtime_messages_retain_values_and_can_change_language(self):
        source = "Kaçırılan 3 yarım hamle otomatik eşleştirildi."
        english = localize(source, language="en")
        self.assertNotEqual(english, source)
        self.assertIn("3", english)
        self.assertEqual(localize(source, language="tr"), source)
        self.assertEqual(source_text(english, language="en"), source)
        for code in LANGUAGES:
            self.assertIn("3", localize(source, language=code))
            self.assertEqual(localize("e2e4", language=code), "e2e4")

    def test_missing_translation_uses_english_and_preserves_unknown_braces(self):
        with patch("chessbot.i18n._load_catalog", side_effect=lambda code: {
                "Test {name} / {missing}": "English {name} / {missing}"
        } if code == "en" else {}):
            self.assertEqual(tr("Test {name} / {missing}", language="de", name="value"),
                             "English value / {missing}")
        literal = 'configuration {"safe": true}'
        self.assertEqual(tr(literal, language="en"), literal)
        self.assertEqual(tr(literal, language="en", unused="value"), literal)

    def test_calibration_capture_caption_and_runtime_states_are_translated(self):
        for code in ("en", "de", "es", "fr", "pt"):
            for source in ("Kalibrasyon alınıyor...", "Başladı", "beyaz", "siyah"):
                with self.subTest(language=code, source=source):
                    translated = localize(source, language=code)
                    self.assertNotEqual(translated, source)
                    self.assertEqual(source_text(translated, language=code), source)


if __name__ == "__main__":
    unittest.main()
