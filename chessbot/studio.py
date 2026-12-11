# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Studio layout. Controls bind to the existing MainWindow controller."""
from __future__ import annotations

from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtWidgets import (
    QBoxLayout, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy, QSpinBox,
    QVBoxLayout, QWidget,
)

from .config import COLORS, MODES, MODE_ORDER
from .branding import CREDIT
from .design import (
    ACCENT, GOLD, AnimatedStack, ArrowSample, ConfidenceMeter, MotionButton,
    PulseBadge, STYLESHEET, Toast, ToggleSwitch, symbol,
)
from .gui_widgets import BoardPreview
from .i18n import LANGUAGES, tr


PAGE_TITLES = [
    ("Oyun masası", "Tahtan, analizin ve bir sonraki hamlen."),
    ("Tahta profili", "Dört köşe seç. Geri kalanını otomatik kalibrasyona bırak."),
    ("Oyun stilleri", "Motorun gücünü ve oyun karakterini ayarla."),
    ("Görünüm", "Oku, hareketleri ve çalışma alanını kendine göre düzenle."),
    ("Oturum günlüğü", "Kalibrasyon, motor ve oyun akışını takip et."),
    ("Ayarlar", "Uygulama dilini ve çalışma alanı tercihlerini düzenle."),
]


def _bind(widget, source: str, setter: str = "setText", **values):
    """Keep source templates on their owner; native Qt setters remain untouched."""
    bindings = getattr(widget, "_studio_bindings", None)
    if bindings is None:
        bindings = widget._studio_bindings = {}
    bindings[setter] = (source, values)
    getattr(widget, setter)(tr(source, **values))
    return widget


def _button(source: str = "", **kwargs) -> MotionButton:
    widget = MotionButton(tr(source), **kwargs)
    _bind(widget, source)
    _bind(widget, source, "setAccessibleName")
    return widget


def _switch(source: str) -> ToggleSwitch:
    widget = ToggleSwitch(tr(source))
    _bind(widget, source)
    _bind(widget, source, "setAccessibleName")
    return widget


def label(text: str, role: str = "", *, wrap=False, dynamic=False,
          translate=True, **values) -> QLabel:
    widget = QLabel(tr(text, **values) if translate else text)
    if translate and not dynamic:
        _bind(widget, text, **values)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def card(title: str = "", subtitle: str = "", name="card", **subtitle_values):
    widget = QFrame()
    widget.setObjectName(name)
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    if title:
        layout.addWidget(label(title, "heading", wrap=True))
    if subtitle:
        layout.addWidget(label(subtitle, "muted", wrap=True, **subtitle_values))
    return widget, layout


def field(title: str, widget: QWidget, caption="") -> QWidget:
    root = QWidget()
    layout = QVBoxLayout(root)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(7)
    caption_label = label(title, "muted")
    caption_label.setBuddy(widget)
    _bind(widget, title, "setAccessibleName")
    if caption:
        _bind(widget, caption, "setAccessibleDescription")
    layout.addWidget(caption_label)
    layout.addWidget(widget)
    if caption:
        layout.addWidget(label(caption, "small", wrap=True))
    return root


class AdaptiveColumns(QWidget):
    def __init__(self, breakpoint=630, parent=None):
        super().__init__(parent)
        self.breakpoint = breakpoint
        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.columns.setContentsMargins(0, 0, 0, 0)
        self.columns.setSpacing(16)

    def resizeEvent(self, event):
        direction = (QBoxLayout.Direction.TopToBottom if self.width() < self.breakpoint
                     else QBoxLayout.Direction.LeftToRight)
        if self.columns.direction() != direction:
            self.columns.setDirection(direction)
        super().resizeEvent(event)


class ModeTile(MotionButton):
    """An actual mode selector, paired with the full description beneath it."""

    def __init__(self, title, key):
        super().__init__(tr(title), icon="knight", role="mode")
        _bind(self, title)
        _bind(self, title, "setAccessibleName")
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setMinimumHeight(46)
        _bind(self, MODES[key]["desc"], "setToolTip")


def retranslate_studio(w) -> None:
    """Refresh static presentation in place without changing control state."""
    root = w._studio_translation_root
    for widget in [root, *root.findChildren(QWidget)]:
        bindings = getattr(widget, "_studio_bindings", {})
        if bindings:
            with QSignalBlocker(widget):
                for setter, (source, values) in bindings.items():
                    getattr(widget, setter)(tr(source, **values))
            widget.updateGeometry()

    with QSignalBlocker(w.color_combo):
        for index in range(w.color_combo.count()):
            key = w.color_combo.itemData(index)
            source = COLORS.get(key, str(key))
            title = tr(source) if key == "auto" else tr("{color} altta", color=tr(source))
            w.color_combo.setItemText(index, title)
    with QSignalBlocker(w.mode_combo):
        for index in range(w.mode_combo.count()):
            key = w.mode_combo.itemData(index)
            w.mode_combo.setItemText(index, tr(MODES[key]["label"]))
    with QSignalBlocker(w.arrow_color):
        for index, source in enumerate(w.arrow_color._studio_item_sources):
            w.arrow_color.setItemText(index, tr(source))
    # Native language names identify the choices consistently in every locale.
    with QSignalBlocker(w.language_combo):
        for index in range(w.language_combo.count()):
            code = w.language_combo.itemData(index)
            w.language_combo.setItemText(index, LANGUAGES[code])
    for button in [*w.nav_buttons, w.compact_button]:
        if getattr(button, "_compact", False):
            button.setToolTip(button.text())


def build_studio(w) -> None:
    w.setStyleSheet(STYLESHEET)
    w.setWindowIcon(symbol("knight", ACCENT, 32))
    root = QWidget()
    w._studio_translation_root = root
    root.setObjectName("studioRoot")
    w.setCentralWidget(root)
    shell = QHBoxLayout(root)
    shell.setContentsMargins(0, 0, 0, 0)
    shell.setSpacing(0)

    # Navigation stays out of the scrolling pages and keeps a clear active state.
    w.sidebar = QFrame()
    w.sidebar.setObjectName("sidebar")
    w.sidebar.setFixedWidth(184)
    rail = QVBoxLayout(w.sidebar)
    rail.setContentsMargins(16, 24, 16, 18)
    rail.setSpacing(8)
    brand = QHBoxLayout()
    brand.setSpacing(10)
    w.brand_mark = QLabel()
    w.brand_mark.setObjectName("monogram")
    w.brand_mark.setPixmap(symbol("knight", GOLD, 24).pixmap(24, 24))
    w.brand_mark.setFixedSize(44, 44)
    w.brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
    brand.addWidget(w.brand_mark)
    w.brand_name = label("CHESS\nASSIST", translate=False)
    w.brand_name.setObjectName("brand")
    brand.addWidget(w.brand_name, 1)
    rail.addLayout(brand)
    rail.addSpacing(28)
    w.nav_caption = label("ÇALIŞMA ALANI", "eyebrow")
    rail.addWidget(w.nav_caption)
    rail.addSpacing(4)
    w.nav_buttons = []
    for index, (title, icon) in enumerate((("Oyun masası", "board"), ("Tahta profili", "corners"),
                                          ("Oyun stilleri", "knight"), ("Görünüm", "spark"),
                                          ("Günlük", "terminal"), ("Ayarlar", "spark"))):
        button = _button(title, icon=icon, role="nav")
        _bind(button, title, "setToolTip")
        button.setCheckable(True)
        button.setAutoExclusive(True)
        button.setMinimumHeight(46)
        button.clicked.connect(lambda checked=False, i=index: w.tabs.setCurrentIndex(i))
        rail.addWidget(button)
        w.nav_buttons.append(button)
    rail.addStretch(1)
    w.rail_engine = label("STOCKFISH", "eyebrow", translate=False)
    rail.addWidget(w.rail_engine)
    w.rail_engine_note = label("Motor bekleniyor", "small", wrap=True, dynamic=True)
    rail.addWidget(w.rail_engine_note)
    rail.addSpacing(14)
    w.compact_button = _button("Mini panel", icon="compact", role="ghost")
    _bind(w.compact_button, "Mini panele geç", "setAccessibleName")
    w.compact_button.clicked.connect(w._toggle_compact)
    rail.addWidget(w.compact_button)
    shell.addWidget(w.sidebar)

    content = QFrame()
    content.setObjectName("contentShell")
    body = QVBoxLayout(content)
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(0)
    shell.addWidget(content, 1)

    header = QHBoxLayout()
    header.setContentsMargins(26, 20, 26, 18)
    header.setSpacing(16)
    heading = QVBoxLayout()
    heading.setSpacing(5)
    w.page_eyebrow = label("STUDIO  /  01", "eyebrow", dynamic=True, translate=False)
    w.page_title = label(PAGE_TITLES[0][0], "title", dynamic=True)
    w.page_subtitle = label(PAGE_TITLES[0][1], "muted", wrap=True, dynamic=True)
    heading.addWidget(w.page_eyebrow)
    heading.addWidget(w.page_title)
    heading.addWidget(w.page_subtitle)
    header.addLayout(heading, 1)
    w.pin_check = _switch("Önde tut")
    _bind(w.pin_check, "Pencereyi diğer uygulamaların önünde tut", "setToolTip")
    w.pin_check.setChecked(w.settings.always_on_top)
    w.pin_check.setMinimumWidth(124)
    w.pin_check.toggled.connect(w._on_pin_toggled)
    header.addWidget(w.pin_check, 0, Qt.AlignmentFlag.AlignTop)
    body.addLayout(header)

    # AnimatedStack retains the familiar currentIndex/count API used by the UI checks.
    w.tabs = AnimatedStack()
    w.tabs.setObjectName("pageStack")
    body.addWidget(w.tabs, 1)

    def page():
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel = QWidget()
        panel.setObjectName("page")
        scroll.setWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(26, 2, 26, 22)
        layout.setSpacing(16)
        w.tabs.addWidget(scroll)
        return layout

    dashboard, profile_page, mode_page, appearance_page, log_page, settings_page = [page() for _ in range(6)]

    # Dashboard: the board owns the most space, with a quiet analysis column.
    columns = AdaptiveColumns(620)
    dashboard.addWidget(columns, 1)
    board_card, board_layout = card(name="boardCard")
    board_layout.setContentsMargins(16, 15, 16, 14)
    board_top = QHBoxLayout()
    board_top.addWidget(label("TAHTA ÖNİZLEMESİ", "eyebrow"), 1)
    w.turn_label = label("Başlangıç dizilimi", "gold", dynamic=True)
    board_top.addWidget(w.turn_label)
    board_layout.addLayout(board_top)
    w.board_preview = BoardPreview()
    w.board_preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    board_layout.addWidget(w.board_preview, 1)
    board_bottom = QHBoxLayout()
    w.profile_summary = label("Profil seçilmedi", "muted", dynamic=True)
    w.profile_summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    board_bottom.addWidget(w.profile_summary, 1)
    w.dashboard_calibrate = _button("Kalibre et", icon="corners", role="ghost")
    w.dashboard_calibrate.setMinimumHeight(34)
    w.dashboard_calibrate.clicked.connect(w.calibrate)
    board_bottom.addWidget(w.dashboard_calibrate)
    board_layout.addLayout(board_bottom)
    fen_row = QHBoxLayout()
    w.fen_edit = QLineEdit()
    w.fen_edit.setReadOnly(True)
    _bind(w.fen_edit, "Takip edilen konum burada görünür", "setPlaceholderText")
    _bind(w.fen_edit, "Takip edilen konumun FEN gösterimi", "setToolTip")
    fen_row.addWidget(w.fen_edit, 1)
    w.copy_fen = _button("", icon="copy", role="ghost")
    w.copy_fen.setFixedWidth(38)
    _bind(w.copy_fen, "Konumu FEN olarak kopyala", "setAccessibleName")
    _bind(w.copy_fen, "Konumu kopyala", "setToolTip")
    w.copy_fen.clicked.connect(w._copy_fen)
    fen_row.addWidget(w.copy_fen)
    board_layout.addLayout(fen_row)
    columns.columns.addWidget(board_card, 7)

    analysis = QWidget()
    analysis.setMinimumWidth(220)
    aside = QVBoxLayout(analysis)
    aside.setContentsMargins(0, 0, 0, 0)
    aside.setSpacing(14)
    autoplay_card, autoplay_layout = card()
    autoplay_layout.setContentsMargins(18, 12, 18, 12)
    autoplay_layout.setSpacing(4)
    w.autoplay_check = _switch("Otomatik oynat")
    _bind(w.autoplay_check, "Açık: hamleleri fareyle oynar. Kapalı: sadece öneri gösterir. Oturum sırasında değiştirilebilir.", "setToolTip")
    w.autoplay_check.toggled.connect(w._on_autoplay_toggled)
    autoplay_layout.addWidget(w.autoplay_check)
    w.autoplay_hint = label("", "small", wrap=True, dynamic=True)
    autoplay_layout.addWidget(w.autoplay_hint)
    aside.addWidget(autoplay_card)
    best_card, best_layout = card(name="bestCard")
    best_layout.setContentsMargins(18, 16, 18, 16)
    best_layout.setSpacing(9)
    top = QHBoxLayout()
    top.addWidget(label("ÖNERİLEN HAMLE", "eyebrow"), 1)
    glyph = QLabel()
    glyph.setPixmap(symbol("spark", ACCENT, 18).pixmap(18, 18))
    top.addWidget(glyph)
    best_layout.addLayout(top)
    w.best_label = label("—", dynamic=True)
    w.best_label.setObjectName("bestMove")
    w.best_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    best_layout.addWidget(w.best_label)
    w.analysis_hint = label("Oyun başladığında öneri burada görünür.", "muted", wrap=True, dynamic=True)
    w.analysis_hint.setTextFormat(Qt.TextFormat.PlainText)
    _bind(w.analysis_hint, "Hamlenin açıklaması", "setAccessibleName")
    w.analysis_hint.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    best_layout.addWidget(w.analysis_hint)
    w.score_label = label("Analiz bekleniyor", dynamic=True)
    w.score_label.setObjectName("score")
    best_layout.addWidget(w.score_label)
    aside.addWidget(best_card)

    reading, reading_layout = card()
    reading_layout.setContentsMargins(18, 16, 18, 16)
    reading_layout.setSpacing(9)
    reading_layout.addWidget(label("DEVAM YOLU", "eyebrow"))
    w.pv_label = label("Henüz analiz yok", wrap=True, dynamic=True)
    w.pv_label.setObjectName("variation")
    w.pv_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    w.pv_label.setMinimumHeight(32)
    reading_layout.addWidget(w.pv_label)
    reading_layout.addSpacing(3)
    reading_layout.addWidget(label("TAHTA OKUMA GÜVENİ", "eyebrow"))
    w.conf_label = ConfidenceMeter()
    w.conf_label.setValue(0)
    reading_layout.addWidget(w.conf_label)
    w.mode_caption = label("Default", dynamic=True)
    w.mode_caption.setObjectName("modeCaption")
    reading_layout.addWidget(w.mode_caption, 0, Qt.AlignmentFlag.AlignLeft)
    aside.addWidget(reading)

    sync_card, sync_layout = card()
    sync_layout.setContentsMargins(18, 12, 18, 12)
    sync_layout.setSpacing(8)
    sync_layout.addWidget(label("Otomatik sıra takibi", "muted"))
    sync_layout.addWidget(label("Sıra yasal hamlelerden bulunur. Gerekirse elle düzelt:",
                                "small", wrap=True))
    sync_row = QHBoxLayout()
    w.btn_sync_me = _button("Bende")
    w.btn_sync_them = _button("Rakipte")
    for button in (w.btn_sync_me, w.btn_sync_them):
        button.setMinimumHeight(36)
        button.setFixedHeight(36)
        _bind(button, "Takip kayarsa doğru hamle sırasını belirt", "setToolTip")
    w.btn_sync_me.clicked.connect(lambda: w._request_sync(True))
    w.btn_sync_them.clicked.connect(lambda: w._request_sync(False))
    sync_row.addWidget(w.btn_sync_me)
    sync_row.addWidget(w.btn_sync_them)
    sync_layout.addLayout(sync_row)
    aside.addWidget(sync_card)
    aside.addStretch(1)
    columns.columns.addWidget(analysis, 4)

    # Calibration stays the same real flow, presented with readable steps.
    intro, intro_layout = card("Bir kez tanıt. Her taşı otomatik tanısın.",
                               "Aynı tema ve yakınlaştırma için kayıtlı profilini kullanabilirsin.")
    steps = QVBoxLayout()
    steps.setSpacing(11)
    for number, title, text in (
        ("01", "Başlangıç dizilimini aç", "Tahta tam görünsün. Koordinatları ve otomatik çevirmeyi kapat."),
        ("02", "Dört dış köşeyi işaretle", "Sol üst → sağ üst → sağ alt → sol alt. Sağ tıkla geri alabilirsin."),
        ("03", "Şablonları otomatik kaydet", "32 taş ve 32 boş kare birlikte öğrenilir ve doğrulanır."),
    ):
        row = QHBoxLayout()
        badge = label(number, "gold", translate=False)
        badge.setFixedWidth(33)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        text_layout.addWidget(label(title, "heading", wrap=True))
        text_layout.addWidget(label(text, "muted", wrap=True))
        row.addLayout(text_layout, 1)
        steps.addLayout(row)
    intro_layout.addSpacing(7)
    intro_layout.addLayout(steps)
    profile_page.addWidget(intro)
    profile_card, profile_layout = card("Kayıtlı profil")
    w.profile_combo = QComboBox()
    _bind(w.profile_combo, "Tahta profili", "setAccessibleName")
    w.profile_combo.currentIndexChanged.connect(w._refresh_session_summary)
    w.color_combo = QComboBox()
    for key, title in COLORS.items():
        w.color_combo.addItem(tr(title) if key == "auto" else tr("{color} altta", color=tr(title)), key)
    _bind(w.color_combo, "Otomatik: altta siyah taşlar varsa siyah, beyaz taşlar varsa beyaz oynar. İstersen yönü elle seçebilirsin.", "setToolTip")
    w.color_combo.currentIndexChanged.connect(w._refresh_session_summary)
    profile_layout.addWidget(field("Profil", w.profile_combo))
    profile_layout.addWidget(field("Tahta yönü / oynadığın taraf", w.color_combo))
    w.btn_calibrate = _button("Yeni kalibrasyon", icon="corners", role="primary")
    w.btn_calibrate.clicked.connect(w.calibrate)
    profile_layout.addWidget(w.btn_calibrate)
    profile_layout.addWidget(label("Temayı, tahta boyutunu veya yakınlaştırmayı değiştirdiğinde yeniden kalibre et.",
                                   "small", wrap=True))
    profile_page.addWidget(profile_card)
    profile_page.addStretch(1)
    w._config_widgets += [profile_card, w.dashboard_calibrate]

    # Actual mode controls: tile and combo selection share one source of truth.
    mode_card, mode_layout = card("Oyun karakteri", "{count} stil. Tek Stockfish motoru.", count=len(MODE_ORDER))
    w.mode_combo = QComboBox()
    for key in MODE_ORDER:
        w.mode_combo.addItem(tr(MODES[key]["label"]), key)
    w.mode_combo.currentIndexChanged.connect(w._update_mode_desc)
    mode_layout.addWidget(field("Aktif stil", w.mode_combo))
    tiles = QGridLayout()
    tiles.setSpacing(8)
    w.mode_tiles = {}
    for i, key in enumerate(MODE_ORDER):
        tile = ModeTile(MODES[key]["label"], key)
        tile.clicked.connect(lambda checked=False, index=i: w.mode_combo.setCurrentIndex(index))
        w.mode_tiles[key] = tile
        tiles.addWidget(tile, i // 3, i % 3)
    mode_layout.addLayout(tiles)
    w.mode_desc = label("", "muted", wrap=True, dynamic=True)
    w.mode_desc.setMinimumHeight(32)
    mode_layout.addWidget(w.mode_desc)
    w.elo_spin = QSpinBox()
    w.elo_spin.setRange(300, 3200)
    w.elo_spin.setSingleStep(50)
    mode_layout.addWidget(field(
        "Human modu · Hedef seviye (Elo)", w.elo_spin,
        "300–3200. Motorun yerel Elo alt sınırının altı kontrollü hatalarla simüle "
        "edilir; bu değerler kalibre edilmiş Elo değildir.",
    ))
    w.max_time_spin = QDoubleSpinBox()
    w.max_time_spin.setRange(1.0, 60.0)
    w.max_time_spin.setSingleStep(1.0)
    w.max_time_spin.setDecimals(0)
    _bind(w.max_time_spin, " sn", "setSuffix")
    mode_layout.addWidget(field(
        "Max modu · Hamle başına düşünme süresi", w.max_time_spin,
        "Yalnızca Max modunda kullanılır. Varsayılan 8 sn; daha uzun süre daha "
        "derin aramaya olanak verir.",
    ))
    mode_page.addWidget(mode_card)

    automation, auto_layout = card("Oynatma davranışı")
    w.suggest_only = _switch("Yalnızca hamle öner")
    _bind(w.suggest_only, "Açıkken fare ile hamle yapılmaz", "setToolTip")
    w.suggest_only.toggled.connect(w._on_suggest_only_toggled)
    w.humanize = _switch("Yumuşak fare hareketleri")
    w.auto_promo = _switch("Terfi taşını otomatik seç")
    auto_layout.addWidget(w.suggest_only)
    auto_layout.addWidget(w.humanize)
    auto_layout.addWidget(w.auto_promo)
    delay_row = QHBoxLayout()
    w.delay_min, w.delay_max = QDoubleSpinBox(), QDoubleSpinBox()
    for spin in (w.delay_min, w.delay_max):
        spin.setRange(0.0, 10.0)
        spin.setSingleStep(0.05)
        spin.setDecimals(2)
        _bind(spin, " sn", "setSuffix")
    delay_row.addWidget(field("En kısa gecikme", w.delay_min))
    delay_row.addWidget(field("En uzun gecikme", w.delay_max))
    auto_layout.addLayout(delay_row)
    mode_page.addWidget(automation)

    engine, engine_layout = card("Motor ve kaynaklar")
    w.engine_label = label("Motor bekleniyor", "muted", wrap=True, dynamic=True)
    w.engine_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    engine_layout.addWidget(w.engine_label)
    erow = QHBoxLayout()
    w.threads_spin, w.hash_spin = QSpinBox(), QSpinBox()
    w.threads_spin.setRange(1, 32)
    w.hash_spin.setRange(32, 4096)
    w.hash_spin.setSingleStep(128)
    _bind(w.hash_spin, " MB", "setSuffix")
    erow.addWidget(field("İş parçacığı", w.threads_spin,
                         "Max modunda tüm CPU iş parçacıkları otomatik kullanılır. "
                         "Bu seçim diğer modlar için korunur."))
    erow.addWidget(field("Hash belleği", w.hash_spin))
    engine_layout.addLayout(erow)
    w.btn_engine = _button("Motoru denetle / indir", icon="download")
    w.btn_engine.clicked.connect(w.ensure_engine_clicked)
    engine_layout.addWidget(w.btn_engine)
    mode_page.addWidget(engine)
    mode_page.addStretch(1)
    w._config_widgets += [mode_card, automation, engine]

    # Appearance is immediately previewed, including reduced motion.
    appearance, appearance_layout = card("Hamle oku", "Değişiklikler açık olan oka anında uygulanır.")
    w.arrow_sample = ArrowSample()
    appearance_layout.addWidget(w.arrow_sample)
    w.show_overlay = _switch("Ekrandaki hamle okunu göster")
    w.show_overlay.toggled.connect(w._on_overlay_toggled)
    appearance_layout.addWidget(w.show_overlay)
    w.arrow_color = QComboBox()
    w.arrow_color._studio_item_sources = []
    for text, color in (("Nane yeşili", "#43e6ac"), ("Altın", "#ffc857"),
                        ("Buz mavisi", "#63b8ff"), ("Mercan", "#ff7c87")):
        w.arrow_color.addItem(tr(text), color)
        w.arrow_color._studio_item_sources.append(text)
    appearance_layout.addWidget(field("Vurgu rengi", w.arrow_color))
    arrow_row = QHBoxLayout()
    w.arrow_width, w.arrow_opacity = QSpinBox(), QSpinBox()
    w.arrow_width.setRange(3, 24)
    _bind(w.arrow_width, " px", "setSuffix")
    w.arrow_opacity.setRange(25, 100)
    _bind(w.arrow_opacity, " %", "setSuffix")
    arrow_row.addWidget(field("Ok kalınlığı", w.arrow_width))
    arrow_row.addWidget(field("Görünürlük", w.arrow_opacity))
    appearance_layout.addLayout(arrow_row)
    w.highlight_check = _switch("Kaynak ve hedef kareleri vurgula")
    appearance_layout.addWidget(w.highlight_check)
    for signal in (w.arrow_color.currentIndexChanged, w.arrow_width.valueChanged,
                   w.arrow_opacity.valueChanged, w.highlight_check.toggled):
        signal.connect(w._apply_overlay_style)
    appearance_page.addWidget(appearance)
    motion_card, motion_layout = card("Daha akıcı bir çalışma alanı")
    w.motion_check = _switch("Arayüz animasyonları")
    w.motion_check.toggled.connect(w._on_motion_toggled)
    motion_layout.addWidget(w.motion_check)
    motion_layout.addWidget(label("Sayfa geçişleri, düğme tepkileri, tahta ve ok geçişleri. "
                                  "Kapattığında tüm kontroller anında güncellenir.", "muted", wrap=True))
    w.save_debug = _switch("Hata görüntülerini kaydet")
    motion_layout.addWidget(w.save_debug)
    appearance_page.addWidget(motion_card)
    appearance_page.addStretch(1)
    w._config_widgets += [w.save_debug]

    # A useful terminal: clipboard feedback and an explicit local clear action.
    log_toolbar = QHBoxLayout()
    w.log_count = label("{count} kayıt", "muted", dynamic=True, count=0)
    log_toolbar.addWidget(w.log_count, 1)
    log_copy = _button("Kopyala", icon="copy")
    log_copy.clicked.connect(w._copy_log)
    log_toolbar.addWidget(log_copy)
    log_clear = _button("Temizle", icon="trash", role="ghost")
    _bind(log_clear, "Yalnızca bu ekrandaki günlüğü temizle", "setToolTip")
    log_clear.clicked.connect(w._clear_log)
    log_toolbar.addWidget(log_clear)
    log_page.addLayout(log_toolbar)
    w.log = QPlainTextEdit()
    w.log.setReadOnly(True)
    w.log.setMinimumHeight(220)
    w.log.setMaximumBlockCount(1500)
    w.log.document().blockCountChanged.connect(w._refresh_log_count)
    log_page.addWidget(w.log, 1)
    log_page.addWidget(label("Günlük ve hata görüntüleri uygulamanın logs klasöründe tutulur.",
                             "small", wrap=True))

    # Language stays available during a session and never enters _config_widgets.
    language_card, language_layout = card("Uygulama dili")
    w.language_combo = QComboBox()
    w.language_combo.setObjectName("languageCombo")
    for code, native_name in LANGUAGES.items():
        w.language_combo.addItem(native_name, code)
    selected_language = getattr(w.settings, "language", "en")
    w.language_combo.setCurrentIndex(max(0, w.language_combo.findData(selected_language)))
    language_layout.addWidget(field(
        "Dil", w.language_combo,
        "Dil değişikliği anında uygulanır ve otomatik kaydedilir.",
    ))
    w.language_combo.currentIndexChanged.connect(w._on_language_changed)
    settings_page.addWidget(language_card)
    developer_card, developer_layout = card("Geliştirici")
    settings_credit = label(CREDIT, "small", translate=False)
    settings_credit.setAccessibleName(CREDIT)
    developer_layout.addWidget(settings_credit)
    license_notice = label(
        '© 2026 stk developer · <a href="https://github.com/stk-developer/'
        'chess-assist-studio/blob/main/LICENSE">GNU GPL v3</a>',
        "small", wrap=True, translate=False,
    )
    license_notice.setTextFormat(Qt.TextFormat.RichText)
    license_notice.setOpenExternalLinks(True)
    developer_layout.addWidget(license_notice)
    developer_layout.addWidget(label("Yeniden dağıtıma izin verilir; garanti yoktur.",
                                     "small", wrap=True))
    source_link = label(
        '<a href="https://github.com/stk-developer/chess-assist-studio">'
        'github.com/stk-developer/chess-assist-studio</a>',
        "small", wrap=True, translate=False,
    )
    source_link.setTextFormat(Qt.TextFormat.RichText)
    source_link.setOpenExternalLinks(True)
    developer_layout.addWidget(source_link)
    settings_page.addWidget(developer_card)
    settings_page.addStretch(1)

    # Global controls never disappear into a settings page or scroll area.
    footer = QFrame()
    footer.setObjectName("footer")
    footer_layout = QVBoxLayout(footer)
    footer_layout.setContentsMargins(26, 12, 26, 14)
    footer_layout.setSpacing(8)
    w.message_label = label("Hazır olduğunda oturumu başlat.", "muted", wrap=True, dynamic=True)
    w.message_label.setMaximumHeight(32)
    footer_layout.addWidget(w.message_label)
    controls = QHBoxLayout()
    controls.setSpacing(10)
    w.state_label = PulseBadge(tr("Hazır"))
    controls.addWidget(w.state_label, 0)
    w.session_label = label("Önce tahtanı tanıt", "small", dynamic=True)
    controls.addWidget(w.session_label, 1)
    w.btn_start = _button("Başlat", icon="play", role="primary", key="F8")
    w.btn_start.setObjectName("startBtn")
    w.btn_start.setMinimumWidth(138)
    w.btn_start.clicked.connect(w.start_bot)
    w.btn_stop = _button("Durdur", icon="stop", role="danger", key="F10")
    w.btn_stop.setObjectName("stopBtn")
    w.btn_stop.setMinimumWidth(132)
    w.btn_stop.clicked.connect(w.stop_bot)
    controls.addWidget(w.btn_start)
    controls.addWidget(w.btn_stop)
    footer_layout.addLayout(controls)
    w.credit_label = label(CREDIT, "small", translate=False)
    w.credit_label.setObjectName("developerCredit")
    w.credit_label.setAccessibleName(CREDIT)
    w.credit_label.setAlignment(Qt.AlignmentFlag.AlignRight)
    footer_layout.addWidget(w.credit_label)
    body.addWidget(footer)
    w.toast = Toast(root)
    w.tabs.currentChanged.connect(w._on_page_changed)
    w._on_page_changed(0)
