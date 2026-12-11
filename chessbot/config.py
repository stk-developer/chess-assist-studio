# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .i18n import normalize_language

ROOT = Path(__file__).resolve().parents[1]


def runtime_data_root() -> Path:
    """Keep EXE preferences outside PyInstaller's bundled, replaceable files."""
    override = os.environ.get("CHESS_ASSIST_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "ChessAssistStudio"
    return ROOT


DATA_ROOT = runtime_data_root()
CONFIG_PATH = DATA_ROOT / "config.json"
PROFILES_DIR = DATA_ROOT / "profiles"
ENGINES_DIR = DATA_ROOT / "engines"
LOGS_DIR = DATA_ROOT / "logs"

for _d in (PROFILES_DIR, ENGINES_DIR, LOGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Stil modları — tam güç araması veya Stockfish adaylarından karaktere göre seçim.
MODES: dict[str, dict[str, str]] = {
    "default": {
        "label": "Default",
        "desc": "En iyi hamle, tam güç, sabit tempo.",
    },
    "aggressive": {
        "label": "Agresif",
        "desc": "Şah baskısı, hücum, taş fedası; skordan ~1.2 piyon feda edebilir.",
    },
    "defensive": {
        "label": "Defansif",
        "desc": "Sağlam yapı, rok, kral güvenliği; gereksiz keskinlikten kaçınır.",
    },
    "trader": {
        "label": "Trader",
        "desc": "Taş değişimi, sadeleştirme, eşit takasları zorlar.",
    },
    "human": {
        "label": "Human",
        "desc": "300–3200 hedef seviye. Motorun yerel Elo alt sınırının altında kontrollü "
                "hatalarla simüle edilir; bu seviyeler kalibre edilmiş Elo değildir.",
    },
    "crazy": {
        "label": "Crazy",
        "desc": "Geniş aday havuzu, yüksek varyans, beklenmedik fedalar.",
    },
    "trapper": {
        "label": "Trapper",
        "desc": "Savunmasız taş avı, çatal/tuzak kurma, kazanç tuzağı.",
    },
    "brilliant": {
        "label": "Brilliant",
        "desc": "Kalite payı içinde motorun doğruladığı fedalara ve taktik fırsatlara "
                "öncelik verir. Sitenin !! etiketini almayı garanti etmez.",
    },
    "max": {
        "label": "Max",
        "desc": "Stockfish tam güç: tüm CPU iş parçacıkları, tek varyant, derinlik sınırı "
                "yok. Düşünme süresini ayarlayabilirsin; seçili Hash belleği kullanılır.",
    },
    "positional": {
        "label": "Pozisyonel",
        "desc": "Taş hareketliliği, merkez kontrolü ve gelişimi gözeterek kaliteli "
                "motor adayları arasından seçim yapar.",
    },
    "endgame": {
        "label": "Oyun sonu",
        "desc": "Geçer piyonları, şahın etkinliğini ve terfi fırsatlarını gözeterek "
                "kaliteli motor adayları arasından seçim yapar.",
    },
    "bullet": {
        "label": "Bullet",
        "desc": "Kısa arama süresinde motorun bulduğu en iyi hamleyi doğrudan seçer; "
                "stil ağırlığıyla başka adaya geçmez.",
    },
}

MODE_ORDER = list(MODES.keys())

COLORS = {"auto": "Otomatik (alttaki taşlar)", "white": "Beyaz", "black": "Siyah"}


@dataclass
class Settings:
    profile: str = ""
    board_color: str = "auto"           # auto: ekranda altta olan taşlardan bulunur
    mode: str = "default"               # MODES anahtarı
    suggest_only: bool = False          # fare otomasyonu kapalı, sadece ok göster
    engine_path: str = ""
    threads: int = max(1, min(8, (os.cpu_count() or 4) - 1))
    hash_mb: int = 512
    human_elo: int = 1500
    max_think_seconds: float = 8.0
    delay_min: float = 0.35
    delay_max: float = 1.10
    humanize_mouse: bool = True
    show_overlay: bool = True
    always_on_top: bool = True
    arrow_color: str = "#43e6ac"
    arrow_width: int = 9
    arrow_opacity: int = 85
    highlight_squares: bool = True
    ui_animations: bool = True
    auto_promotion: bool = True
    monitor_index: int = 0              # 0 = mss virtual "all monitors"
    save_debug: bool = True
    language: str = "en"


def load_settings() -> Settings:
    raw: dict = {}
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text("utf-8"))
        except Exception:
            raw = {}
    if not isinstance(raw, dict):
        raw = {}
    fields = Settings.__dataclass_fields__
    clean = {k: v for k, v in raw.items() if k in fields}
    st = Settings(**clean)
    st.language = normalize_language(st.language)
    if st.mode not in MODES:
        st.mode = "default"
    if st.board_color not in COLORS:
        st.board_color = "auto"
    return st


def save_settings(st: Settings) -> None:
    CONFIG_PATH.write_text(json.dumps(asdict(st), indent=2, ensure_ascii=False), "utf-8")


def profile_dir(name: str) -> Path:
    return PROFILES_DIR / name


def list_profiles() -> list[str]:
    if not PROFILES_DIR.exists():
        return []
    return sorted(p.name for p in PROFILES_DIR.iterdir()
                  if (p / "profile.json").exists() and not p.name.startswith("_"))
