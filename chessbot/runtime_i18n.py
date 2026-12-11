# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Translate display text from the worker without changing its protocol.

Keep the original worker string and call ``localize`` again on language changes.
``source_text`` is a best-effort inverse for labels whose source was not retained;
identical translations of different Turkish phrases are inherently ambiguous.
This module has no Qt, configuration, engine, or screen-capture dependencies.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib.resources import files
from string import Formatter

from .i18n import get_language, normalize_language, tr

__all__ = ["localize", "source_text"]

_FORMATTER = Formatter()
_HEADER = "# made by stk developer"
_TIMESTAMP = re.compile(r"\A(\[\d{2}:\d{2}:\d{2}\] )(.*)\Z", re.DOTALL)
_PATH = re.compile(r"\A(?:[A-Za-z]:[\\/]|\\\\|https?://|file://)")
_ASSET_ERROR = re.compile(r"\A([^\r\n]+?\.(?:zip|exe): )(.*)\Z", re.DOTALL)
_MAX_DEPTH = 12

# These slots contain identifiers, notation, paths, numeric output, or raw data.
# Other slots can contain another Turkish message and are translated recursively.
# English white/black are translated only in explicit board-colour contexts.
_OPAQUE_FIELDS: dict[str, frozenset[str]] = {
    "Motor: {v0}": frozenset({"v0"}),
    "Profil: {v0} ({v1}) — mod: {v2}": frozenset({"v0", "v2"}),
    "Tahta yakalanıyor: bbox={v0}. Otomasyon {v1}.": frozenset({"v0"}),
    "{v0} hamlesi (tolerans {v1}): {v2}": frozenset({"v1", "v2"}),
    "{v0} hamlesi: {v1}": frozenset({"v1"}),
    "biz: {v0}": frozenset({"v0"}),
    "rakip: {v0}": frozenset({"v0"}),
    "Oyun bitti: {v0}": frozenset({"v0"}),
    "Oyun bitti — {v0}": frozenset({"v0"}),
    "En iyi: {v0} ({v1}) süre={v2}s": frozenset({"v0", "v1", "v2"}),
    "Öneri: {v0} ({v1})": frozenset({"v0", "v1"}),
    "Otomatik hamle uygulanıyor: {v0} ({v1}), {v2} altta.": frozenset({"v0", "v1"}),
    "Terfi: {v0} tıklanıyor (skor {v1}).": frozenset({"v0", "v1"}),
    "Debug görüntü: {v0}": frozenset({"v0"}),
    "Senkron: {v0} sırası, {v1}": frozenset({"v1"}),
    "Senkron: senin sırası, {v0}": frozenset({"v0"}),
    "Senkron: rakibin sırası, {v0}": frozenset({"v0"}),
    "biz hamlesi: {v0}": frozenset({"v0"}),
    "rakip hamlesi: {v0}": frozenset({"v0"}),
    "biz hamlesi (tolerans {v0}): {v1}": frozenset({"v0", "v1"}),
    "rakip hamlesi (tolerans {v0}): {v1}": frozenset({"v0", "v1"}),
    "Kaçırılan {v0} yarım hamle otomatik eşleştirildi.": frozenset({"v0"}),
    "Hamle doğrulandı; {v0} ilgisiz düşük güvenli kare korundu.": frozenset({"v0"}),
    "Stockfish indiriliyor: {v0} (~{v1} MB)": frozenset({"v0", "v1"}),
    "  %{v0}": frozenset({"v0"}),
    "Motor hazır: {v0} — {v1}": frozenset({"v0", "v1"}),
    "Motor hazır: {v0}": frozenset({"v0"}),
    "  {v0} bu CPU'da çalışmadı, sıradaki deneniyor.": frozenset({"v0"}),
    "Profil bulunamadı: {v0}": frozenset({"v0"}),
    "Profil yazıldı: {v0} — doğrulama: {v1}": frozenset({"v0"}),
    "Kalibrasyon görüntüsü alındı ({v0}x{v1}).": frozenset({"v0", "v1"}),
    "Kalibrasyon tamam.\nProfil: {v0}\nOrtalama güven: {v1}\nÖnizleme: {v2}": frozenset({"v0", "v1", "v2"}),
    "Kalibrasyon tamam. | Profil: {v0} | Ortalama güven: {v1} | Önizleme: {v2}": frozenset({"v0", "v1", "v2"}),
    "Kalibrasyon kaydedildi ancak doğrulama hatalı.\nHatalı kare sayısı: {v0}\n{v1}\n\nTahta başlangıç diziliminde ve tam görünür olmalı. Tekrar dene.": frozenset({"v0", "v1"}),
    "Kalibrasyon doğrulama hatası: {v0} kare.": frozenset({"v0"}),
    "{v0} kayıt": frozenset({"v0"}),
    "{v0}  ·  Otomatik · {v1} altta": frozenset({"v0"}),
    "{v0}  ·  Otomatik · yön bekleniyor": frozenset({"v0"}),
    "{v0}  ·  {v1} altta": frozenset({"v0"}),
    "Max: tam güç, tüm CPU iş parçacıkları, {v0} sn, tek ana varyant.": frozenset({"v0"}),
    "Human {v0}: sığ analiz ve kontrollü hata seçimi.": frozenset({"v0"}),
    "Human {v0}: Elo sınırı ve insan tarzı seçim.": frozenset({"v0"}),
    "{v0}/4 — Tahtanın {v1} köşesine tıkla": frozenset({"v0"}),
    "Kalibrasyon | {v0}": frozenset({"v0"}),
    "Kalibrasyon profili | {v0}": frozenset({"v0"}),
    "Kalibrasyon hatası | {v0}": frozenset({"v0"}),
    "Kalibrasyon OK | {v0}": frozenset({"v0"}),
    "Kalibrasyon uyarısı | {v0}": frozenset({"v0"}),
    "Motor hatası | {v0}": frozenset({"v0"}),
    "Profil | {v0}": frozenset({"v0"}),
}
_COLOUR_FIELDS = {
    "Alttaki taş rengi otomatik algılandı: {v0}": "v0",
    "Otomatik hamle uygulanıyor: {v0} ({v1}), {v2} altta.": "v2",
}


def _fields(template: str) -> frozenset[str]:
    """Catalog placeholders are plain named v0/v1 fields, never expressions."""
    names = set()
    for _literal, name, specification, conversion in _FORMATTER.parse(template):
        if name is not None:
            if not re.fullmatch(r"v\d+", name) or specification or conversion:
                raise ValueError("Runtime catalogs require plain {v0} fields")
            names.add(name)
    return frozenset(names)


@lru_cache(maxsize=10)
def _read_catalog(language: str, runtime: bool = True) -> dict[str, str]:
    filename = f"runtime_{language}.json" if runtime else f"{language}.json"
    try:
        content = files(__package__).joinpath("locales", filename).read_text(encoding="utf-8")
        catalog = json.loads(content)
    except (OSError, UnicodeError, ValueError):
        return {}
    if not isinstance(catalog, dict):
        return {}
    result = {}
    for source, translated in catalog.items():
        if source == _HEADER or not isinstance(source, str) or not isinstance(translated, str):
            continue
        if runtime:
            try:
                if _fields(source) != _fields(translated):
                    continue
            except ValueError:
                continue
        result[source] = translated
    return result


@lru_cache(maxsize=5)
def _catalog(language: str) -> dict[str, str]:
    return {**_read_catalog("en"), **_read_catalog(language)}


@lru_cache(maxsize=1024)
def _compile(template: str) -> re.Pattern[str]:
    parts = [r"\A"]
    seen = set()
    for literal, name, _specification, _conversion in _FORMATTER.parse(template):
        parts.append(re.escape(literal))
        if name is not None:
            parts.append(f"(?P={name})" if name in seen else f"(?P<{name}>.*?)")
            seen.add(name)
    parts.append(r"\Z")
    return re.compile("".join(parts), re.DOTALL)


def _specificity(template: str) -> int:
    return sum(len(literal) for literal, *_ in _FORMATTER.parse(template))


@lru_cache(maxsize=10)
def _patterns(language: str, reverse: bool) -> tuple:
    patterns = []
    for source, translated in _catalog(language).items():
        if _fields(source):
            template = translated if reverse else source
            patterns.append((_specificity(template), source, translated, _compile(template)))
    patterns.sort(key=lambda entry: entry[0], reverse=True)
    return tuple(patterns)


@lru_cache(maxsize=5)
def _reverse_exact(language: str) -> dict[str, str]:
    result = {}
    core = {**_read_catalog("en", False), **_read_catalog(language, False)}
    for source, translated in core.items():
        if "{" not in source and "{" not in translated:
            result.setdefault(translated, source)
    # Runtime entries take precedence over the general UI catalog.
    for source, translated in _catalog(language).items():
        if not _fields(source):
            result[translated] = source
    return result


@lru_cache(maxsize=5)
def _sentence_sources(language: str) -> tuple[str, ...]:
    return tuple(sorted((source for source in _catalog(language)
                         if not _fields(source) and source.endswith(".")), key=len, reverse=True))


def _colour(value: str, language: str, reverse: bool) -> str:
    if not reverse:
        return _convert({"white": "beyaz", "black": "siyah"}.get(value, value), language, False, 1)
    original = _convert(value, language, True, 1)
    return {"beyaz": "white", "siyah": "black"}.get(original, original)


def _convert(text: str, language: str, reverse: bool, depth: int) -> str:
    if not text or depth >= _MAX_DEPTH or _PATH.match(text) or text == _HEADER:
        return text
    catalog = _catalog(language)
    if reverse:
        exact = _reverse_exact(language).get(text)
    else:
        exact = catalog.get(text)
    if exact is not None:
        return exact

    # Peel the log envelope before a template with a leading placeholder can
    # absorb its timestamp (for example "{v0} hamlesi: {v1}").
    timestamp = _TIMESTAMP.fullmatch(text)
    if timestamp:
        return timestamp[1] + _convert(timestamp[2], language, reverse, depth + 1)

    # Match the most specific complete message before decomposing its envelope.
    for _score, source, translated, pattern in _patterns(language, reverse):
        match = pattern.fullmatch(text)
        if match is None:
            continue
        values = match.groupdict()
        for name, value in values.items():
            if name in _OPAQUE_FIELDS.get(source, ()):
                continue
            if name == _COLOUR_FIELDS.get(source):
                values[name] = _colour(value, language, reverse)
            else:
                values[name] = _convert(value, language, reverse, depth + 1)
        return (source if reverse else translated).format_map(values)

    # Recommendation suffixes use exactly this delimiter. Only decompose when
    # the leading message is known, so arbitrary text is never substring-edited.
    if " · " in text:
        first, rest = text.split(" · ", 1)
        converted = _convert(first, language, reverse, depth + 1)
        if converted != first:
            return converted + " · " + _convert(rest, language, reverse, depth + 1)

    # Tracker logs append UCI moves to a complete static/template sentence.
    # Pending-move warnings also prepend a complete sentence to another status.
    for source in _sentence_sources(language):
        prefix = catalog[source] if reverse else source
        if text.startswith(prefix + " "):
            remainder = text[len(prefix) + 1:]
            return (source if reverse else catalog[source]) + " " + _convert(
                remainder, language, reverse, depth + 1)
    # A recovered-plies sentence itself has a numeric placeholder.
    recovery = "Kaçırılan {v0} yarım hamle otomatik eşleştirildi."
    recovery_prefix = catalog.get(recovery, recovery) if reverse else recovery
    boundary = text.find(". ")
    if boundary != -1:
        head, tail = text[:boundary + 1], text[boundary + 2:]
        if _compile(recovery_prefix).fullmatch(head):
            return _convert(head, language, reverse, depth + 1) + " " + tail

    # Download failures retain the archive/executable name, including spaces.
    asset_error = _ASSET_ERROR.fullmatch(text)
    if asset_error:
        return asset_error[1] + _convert(asset_error[2], language, reverse, depth + 1)
    if " | " in text:
        first, rest = text.split(" | ", 1)
        converted = _convert(first, language, reverse, depth + 1)
        if converted != first:
            return converted + " | " + _convert(rest, language, reverse, depth + 1)
    return text if reverse else tr(text, language=language)


@lru_cache(maxsize=4096)
def _render(text: str, language: str, reverse: bool) -> str:
    return _convert(text, language, reverse, 0)


def localize(text: str, *, language: str | None = None) -> str:
    """Translate a raw Turkish display string; unknown text passes unchanged.

    Exact runtime entries win over anchored source templates, then core ``tr``.
    Placeholder values are translated only when their field is not opaque.
    Pass worker state/message strings individually; never rewrite the payload.
    Turkish returns the original string byte-for-byte (including whitespace).
    """
    code = normalize_language(get_language() if language is None else language)
    return text if code == "tr" else _render(text, code, False)


def source_text(text: str, *, language: str | None = None) -> str:
    """Recover a Turkish source using the language that rendered ``text``.

    Use ``localize(source_text(label, language=old), language=new)`` for an
    existing label. Retaining the raw incoming message is more reliable when
    two source messages have the same translation or placeholder values collide.
    """
    code = normalize_language(get_language() if language is None else language)
    return text if code == "tr" else _render(text, code, True)
