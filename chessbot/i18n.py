# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Source-based UI translations, with no GUI or configuration dependencies."""
from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from string import Formatter


LANGUAGES: dict[str, str] = {
    "en": "English",
    "tr": "Türkçe",
    "de": "Deutsch",
    "es": "Español",
    "fr": "Français",
    "pt": "Português",
}

_language = "en"
_formatter = Formatter()
_format_errors = (KeyError, IndexError, ValueError, AttributeError, TypeError)


def normalize_language(value: object) -> str:
    """Accept supported codes and locale variants; use English otherwise."""
    if not isinstance(value, str):
        return "en"
    code = value.strip().lower().replace("_", "-")
    code = code.split(".", 1)[0].split("@", 1)[0].split("-", 1)[0]
    return code if code in LANGUAGES else "en"


def set_language(value: object) -> str:
    """Set and return the process's current UI language."""
    global _language
    _language = normalize_language(value)
    return _language


def get_language() -> str:
    """Return the current UI language (English until explicitly set)."""
    return _language


@lru_cache(maxsize=len(LANGUAGES) - 1)
def _load_catalog(language: str) -> dict[str, str]:
    """Read each packaged UTF-8 catalog only on its first use."""
    try:
        resource = files(__package__).joinpath("locales", f"{language}.json")
        catalog = json.loads(resource.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return {}
    if not isinstance(catalog, dict):
        return {}
    return {key: value for key, value in catalog.items()
            if isinstance(key, str) and isinstance(value, str) and value}


def _format(template: str, values: dict[str, object]) -> str:
    """Format supplied fields while retaining unknown or malformed brace text."""
    try:
        return template.format(**values)
    except _format_errors:
        pass

    # A missing field should not prevent other, supplied fields from rendering.
    # Parse first so malformed literal braces leave the entire template intact.
    try:
        fields = list(_formatter.parse(template))
    except ValueError:
        return template
    result = []
    position = 0
    for literal, name, specification, conversion in fields:
        result.append(literal)
        # Formatter collapses escaped braces in literal text; track the original
        # spelling so an unknown field, including an empty format spec, survives.
        for _character in literal:
            position += 2 if template[position:position + 2] in ("{{", "}}") else 1
        if name is None:
            continue
        end = position + len(name) + 1
        if conversion:
            end += len(conversion) + 1
        if template[end:end + 1] == ":":
            end += len(specification) + 1
        field = template[position:end + 1]
        position = end + 1
        try:
            result.append(field.format(**values))
        except _format_errors:
            result.append(field)
    return "".join(result)


def tr(source: str, *, language: str | None = None, **values: object) -> str:
    """Translate a Turkish source template and optionally format named values.

    Turkish uses the source verbatim. Other languages fall back to the English
    catalog, then to the source when no translation is available. With no values,
    braces are never interpreted. Unknown fields remain visible when formatting.
    """
    code = get_language() if language is None else normalize_language(language)
    translated = source
    if code != "tr":
        translated = _load_catalog(code).get(source)
        if translated is None:
            translated = _load_catalog("en").get(source, source)
    return _format(translated, values) if values else translated
