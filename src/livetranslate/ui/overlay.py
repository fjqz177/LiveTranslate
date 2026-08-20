import os
from typing import ClassVar

import psutil
from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
    pyqtSlot,
)
from PyQt6.QtGui import QColor, QCursor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import LANGUAGES, t

# Theme data lives in theme.py (single source of truth). DEFAULT_STYLE is
# re-exported here for backward compatibility with existing importers; the
# META_COLOR_* constants are the overlay's semantic accent palette (UI-4).
from livetranslate.core.theme import (
    DEFAULT_STYLE,
    META_COLOR_ASR,
    META_COLOR_MENU_BG,
    META_COLOR_MENU_BORDER,
    META_COLOR_MENU_FG,
    META_COLOR_SEPARATOR,
    META_COLOR_SOURCE_LANG,
    META_COLOR_TL,
    hex_to_rgba,
    migrate_style,
)
from livetranslate.platform import window as winutil


class ChatMessage(QWidget):
    """Single chat message widget with original + async translation."""

    def __init__(
        self,
        msg_id: int,
        timestamp: str,
        original: str,
        source_lang: str,
        asr_ms: float,
        style: dict | None = None,
        compact: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.msg_id = msg_id
        self._original = original
        self._translated = ""
        self._timestamp = timestamp
        self._source_lang = source_lang
        self._asr_ms = asr_ms
        self._translate_ms = 0.0
        self._style = dict(style) if style else dict(DEFAULT_STYLE)
        self._compact = compact
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 4, 8, 4)
        self._layout.setSpacing(2)

        s = self._style
        self._header_label = QLabel(self._build_header_html(s))
        self._header_label.setFont(QFont(s["original_font_family"], s["original_font_size"]))
        self._header_label.setTextFormat(Qt.TextFormat.RichText)
        self._header_label.setWordWrap(True)
        self._header_label.setStyleSheet("background: transparent;")
        self._layout.addWidget(self._header_label)

        self._trans_label = QLabel(
            f'<span style="color:#999; font-style:italic;">{t("translating")}</span>'
        )
        self._trans_label.setFont(QFont(s["translation_font_family"], s["translation_font_size"]))
        self._trans_label.setTextFormat(Qt.TextFormat.RichText)
        self._trans_label.setWordWrap(True)
        self._trans_label.setStyleSheet("background: transparent;")
        self._layout.addWidget(self._trans_label)

        self._apply_outline(s)

    def _apply_outline(self, s: dict) -> None:
        """Outline compensation for translucent presets (CORE-9): when the
        style declares outline_compensation >= 2 px, draw a dark halo around
        the subtitle text so readability no longer depends on the desktop
        behind the window (theme.validate_style_contrast enforces the field
        for bg_opacity < 200)."""
        outline = int(s.get("outline_compensation", 0))
        for label in (self._header_label, self._trans_label):
            if outline >= 2:
                effect = QGraphicsDropShadowEffect(label)
                effect.setBlurRadius(outline * 2)
                effect.setOffset(0)
                effect.setColor(QColor(0, 0, 0))
                label.setGraphicsEffect(effect)
            else:
                label.setGraphicsEffect(None)

    def _build_header_html(self, s):
        if self._compact:
            return (
                f'<span style="color:{META_COLOR_SOURCE_LANG};">[{self._source_lang}]</span> '
                f'<span style="color:{s["original_color"]};">{_escape(self._original)}</span>'
            )
        return (
            f'<span style="color:{s["timestamp_color"]};">[{self._timestamp}]</span> '
            f'<span style="color:{META_COLOR_SOURCE_LANG};">[{self._source_lang}]</span> '
            f'<span style="color:{s["original_color"]};">{_escape(self._original)}</span> '
            f'<span style="color:{META_COLOR_ASR}; font-size:9pt;">ASR {self._asr_ms:.0f}ms</span>'
        )

    def update_streaming(self, partial_text: str):
        """Update translation label with partial streaming text (throttled)."""
        self._pending_streaming = partial_text
        if not hasattr(self, "_streaming_timer"):
            # Parented to self so it dies with the widget (no dangling timer
            # firing on a deleted C++ object after clear() / message eviction).
            self._streaming_timer = QTimer(self)
            self._streaming_timer.setSingleShot(True)
            self._streaming_timer.setInterval(50)
            self._streaming_timer.timeout.connect(self._flush_streaming)
        if not self._streaming_timer.isActive():
            self._flush_streaming()
            self._streaming_timer.start()

    def _flush_streaming(self):
        text = getattr(self, "_pending_streaming", None)
        if text is None:
            return
        self._pending_streaming = None
        s = self._style
        self._trans_label.setText(
            f'<span style="color:{s["translation_color"]};">&gt; {_escape(text)}</span>'
        )

    def set_translation(self, translated: str, translate_ms: float):
        self._translated = translated or ""
        self._translate_ms = translate_ms
        # Stop streaming throttle if active
        if hasattr(self, "_streaming_timer"):
            self._streaming_timer.stop()
            self._pending_streaming = None
        s = self._style
        if translated:
            if self._compact:
                self._trans_label.setText(
                    f'<span style="color:{s["translation_color"]};">&gt; {_escape(translated)}</span>'
                )
            else:
                self._trans_label.setText(
                    f'<span style="color:{s["translation_color"]};">&gt; {_escape(translated)}</span> '
                    f'<span style="color:{META_COLOR_TL}; font-size:9pt;">TL {translate_ms:.0f}ms</span>'
                )
        else:
            self._trans_label.setText(
                f'<span style="color:#aaa; font-style:italic;">&gt; {t("same_language")}</span>'
            )

    def apply_style(self, s: dict):
        self._style = dict(s)
        self._header_label.setText(self._build_header_html(s))
        self._header_label.setFont(QFont(s["original_font_family"], s["original_font_size"]))
        self._trans_label.setFont(QFont(s["translation_font_family"], s["translation_font_size"]))
        self._apply_outline(s)
        if self._translated:
            if self._compact:
                self._trans_label.setText(
                    f'<span style="color:{s["translation_color"]};">&gt; {_escape(self._translated)}</span>'
                )
            else:
                self._trans_label.setText(
                    f'<span style="color:{s["translation_color"]};">&gt; {_escape(self._translated)}</span> '
                    f'<span style="color:{META_COLOR_TL}; font-size:9pt;">TL {self._translate_ms:.0f}ms</span>'
                )

    def set_compact(self, compact: bool):
        self._compact = bool(compact)
        self.apply_style(self._style)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(
            f"""
            QMenu {{ background: {META_COLOR_MENU_BG}; color: {META_COLOR_MENU_FG};
                     border: 1px solid {META_COLOR_MENU_BORDER}; }}
            QMenu::item:selected {{ background: #444; }}
            QMenu::separator {{ height: 1px; background: {META_COLOR_MENU_BORDER}; margin: 4px 0; }}
            """
        )
        copy_orig = menu.addAction(t("copy_original"))
        copy_trans = menu.addAction(t("copy_translation"))
        copy_all = menu.addAction(t("copy_all"))
        menu.addSeparator()
        export_menu = menu.addMenu(t("export_menu"))
        export_orig = export_menu.addAction(t("export_original"))
        export_trans = export_menu.addAction(t("export_translation"))
        export_both = export_menu.addAction(t("export_all"))
        menu.addSeparator()
        clear_list = menu.addAction(t("clear_list"))
        action = menu.exec(event.globalPos())
        if action == copy_orig:
            QApplication.clipboard().setText(self._original)
        elif action == copy_trans:
            QApplication.clipboard().setText(self._translated)
        elif action == copy_all:
            QApplication.clipboard().setText(f"{self._original}\n{self._translated}")
        elif action == clear_list:
            overlay = self.window()
            if hasattr(overlay, "_on_clear"):
                overlay._on_clear()
        elif action in (export_orig, export_trans, export_both):
            mode = {export_orig: "original", export_trans: "translation", export_both: "both"}[
                action
            ]
            overlay = self.window()
            if hasattr(overlay, "export_messages"):
                overlay.export_messages(mode, parent=self)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_BTN_CSS = """
    QPushButton {
        background: rgba(22,27,34,160);
        border: 1px solid rgba(35,42,53,200);
        border-radius: 4px;
        color: #A9B2BF;
        font-size: 11px;
        padding: 0 8px;
    }
    QPushButton:hover {
        background: rgba(35,42,53,200);
        color: #F2F4F7;
    }
    QPushButton:pressed {
        background: rgba(16,20,27,220);
        padding-top: 1px;
    }
"""

_BAR_CSS_TPL = """
    QProgressBar {{
        background: rgba(255,255,255,15);
        border: 1px solid rgba(255,255,255,30);
        border-radius: 3px;
        text-align: center;
        font-size: 8pt;
        color: #aaa;
    }}
    QProgressBar::chunk {{
        background: {color};
        border-radius: 2px;
    }}
"""


class MonitorBar(QWidget):
    """Compact system monitor displayed in the overlay."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(2)

        row1 = QHBoxLayout()
        row1.setSpacing(6)

        # MIC bar (hidden when mic is disabled)
        self._mic_lbl = QLabel("MIC")
        self._mic_lbl.setFixedWidth(26)
        self._mic_lbl.setFont(QFont("Consolas", 8))
        self._mic_lbl.setStyleSheet("color: #888; background: transparent;")
        self._mic_lbl.setVisible(False)
        row1.addWidget(self._mic_lbl)

        self._mic_bar = QProgressBar()
        self._mic_bar.setRange(0, 100)
        self._mic_bar.setFixedHeight(14)
        self._mic_bar.setTextVisible(True)
        self._mic_bar.setFormat("%v%")
        self._mic_bar.setStyleSheet(_BAR_CSS_TPL.format(color="#c586c0"))
        self._mic_bar.setVisible(False)
        row1.addWidget(self._mic_bar)

        rms_lbl = QLabel("RMS:")
        rms_lbl.setFixedWidth(26)
        rms_lbl.setFont(QFont("Consolas", 8))
        rms_lbl.setStyleSheet("color: #888; background: transparent;")
        row1.addWidget(rms_lbl)

        self._rms_bar = QProgressBar()
        self._rms_bar.setRange(0, 100)
        self._rms_bar.setFixedHeight(14)
        self._rms_bar.setTextVisible(True)
        self._rms_bar.setFormat("%v%")
        self._rms_bar.setStyleSheet(_BAR_CSS_TPL.format(color="#4ec9b0"))
        row1.addWidget(self._rms_bar)

        vad_lbl = QLabel("VAD:")
        vad_lbl.setFixedWidth(26)
        vad_lbl.setFont(QFont("Consolas", 8))
        vad_lbl.setStyleSheet("color: #888; background: transparent;")
        row1.addWidget(vad_lbl)

        self._vad_bar = QProgressBar()
        self._vad_bar.setRange(0, 100)
        self._vad_bar.setFixedHeight(14)
        self._vad_bar.setTextVisible(True)
        self._vad_bar.setFormat("%v%")
        self._vad_bar.setStyleSheet(_BAR_CSS_TPL.format(color="#dcdcaa"))
        row1.addWidget(self._vad_bar)

        layout.addLayout(row1)

        # Cost is shown in its own label so long counters can never push it
        # out of view; the stats label must not drive the window width.
        self._cost_label = QLabel()
        self._cost_label.setFont(QFont("Consolas", 8))
        self._cost_label.setStyleSheet("color: #fa5; background: transparent;")
        self._cost_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout.addWidget(self._cost_label, 0, Qt.AlignmentFlag.AlignRight)

        self._stats_label = QLabel()
        self._stats_label.setFont(QFont("Consolas", 8))
        self._stats_label.setStyleSheet("color: #888; background: transparent;")
        self._stats_label.setTextFormat(Qt.TextFormat.RichText)
        self._stats_label.setWordWrap(True)
        # Ignored horizontally: the label wraps instead of widening the window.
        self._stats_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self._stats_label)

        self._proc = psutil.Process(os.getpid())
        self._proc.cpu_percent(interval=None)  # Prime the counter
        self._cpu = 0
        self._ram_mb = 0.0
        self._gpu_text = "N/A"
        self._asr_device = ""
        self._asr_count = 0
        self._tl_count = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._cost = 0.0
        self._last_stats_text = None
        self._last_cost_text = None

        self._sys_timer = QTimer(self)
        self._sys_timer.timeout.connect(self._update_system)
        self._sys_timer.start(1000)
        self._update_system()
        self._refresh_stats()

    def update_audio(self, rms: float, vad: float, mic_rms=None):
        self._rms_bar.setValue(min(100, int(rms * 500)))
        self._vad_bar.setValue(min(100, int(vad * 100)))
        mic_active = mic_rms is not None
        if self._mic_lbl.isVisible() != mic_active:
            self._mic_lbl.setVisible(mic_active)
            self._mic_bar.setVisible(mic_active)
        if mic_active:
            self._mic_bar.setValue(min(100, int(mic_rms * 500)))

    def update_asr_device(self, device: str):
        self._asr_device = device
        self._refresh_stats()

    def update_pipeline_stats(
        self, asr_count, tl_count, prompt_tokens, completion_tokens, cost=0.0
    ):
        self._asr_count = asr_count
        self._tl_count = tl_count
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self._cost = cost
        self._refresh_stats()

    def _update_system(self):
        try:
            self._cpu = int(self._proc.cpu_percent(interval=None) / os.cpu_count())
            self._ram_mb = self._proc.memory_info().rss / 1024 / 1024
        except Exception:
            pass
        try:
            import torch

            if torch.cuda.is_available():
                alloc = torch.cuda.memory_allocated() / 1024 / 1024
                self._gpu_text = f"{alloc:.0f}MB"
            else:
                self._gpu_text = "N/A"
        except Exception:
            self._gpu_text = "N/A"
        self._refresh_stats()

    @staticmethod
    def _fmt_count(value: int) -> str:
        """Compact token count: 1234 -> 1.2k, 1_500_000 -> 1.5M."""
        if value >= 1_000_000:
            return f"{value / 1_000_000:.1f}M"
        if value >= 1_000:
            return f"{value / 1_000:.1f}k"
        return str(int(value))

    @staticmethod
    def _fmt_cost(value: float) -> str:
        """Cost with adaptive precision so it stays short (<= 8 chars)."""
        if value >= 10_000:
            return f"{value:.0f}"
        if value >= 1_000:
            return f"{value:.1f}"
        if value >= 100:
            return f"{value:.2f}"
        if value >= 1:
            return f"{value:.3f}"
        return f"{value:.4f}"

    def _refresh_stats(self):
        total = self._prompt_tokens + self._completion_tokens
        tokens_str = self._fmt_count(total)
        dev_str = ""
        if self._asr_device:
            dev_color = "#4ec9b0" if "cuda" in self._asr_device.lower() else "#dcdcaa"
            dev_str = (
                f'<span style="color:{dev_color};">{self._asr_device}</span> '
                f'<span style="color:#555;">|</span> '
            )
        # Cost label: always rendered, even at 0, so its space is reserved and
        # it can never be pushed out by growing counters.
        from livetranslate.core.i18n import get_lang

        symbol = "¥" if get_lang() == "zh" else "$"
        cost_text = f"{symbol}{self._fmt_cost(self._cost)}" if self._cost > 0 else f"{symbol}0.0000"
        if cost_text != self._last_cost_text:
            self._last_cost_text = cost_text
            self._cost_label.setText(cost_text)
            self._cost_label.setToolTip(f"{symbol}{self._cost:.6f}")
        stats_text = (
            f"{dev_str}"
            f'<span style="color:{META_COLOR_SOURCE_LANG};">CPU</span> {self._cpu}% '
            f'<span style="color:{META_COLOR_SOURCE_LANG};">RAM</span> {self._ram_mb:.0f}MB '
            f'<span style="color:{META_COLOR_SOURCE_LANG};">GPU</span> {self._gpu_text} '
            f'<span style="color:{META_COLOR_SEPARATOR};">|</span> '
            f'<span style="color:{META_COLOR_ASR};">ASR</span> {self._asr_count} '
            f'<span style="color:{META_COLOR_TL};">TL</span> {self._tl_count} '
            f'<span style="color:#c9c;">Tok</span> {tokens_str} '
            f'<span style="color:#666;">({self._fmt_count(self._prompt_tokens)}'
            f"\u2191{self._fmt_count(self._completion_tokens)}\u2193)</span>"
        )
        # Skip the per-second relayout when nothing changed
        if stats_text != self._last_stats_text:
            self._last_stats_text = stats_text
            self._stats_label.setText(stats_text)


class _DragArea(QWidget):
    """Small draggable area (title + grip)."""

    drag_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(QCursor(Qt.CursorShape.SizeAllCursor))
        self._drag_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = (
                event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        if self._drag_pos:
            self._drag_pos = None
            self.drag_finished.emit()


_COMBO_CSS = """
    QComboBox {
        background: rgba(22,27,34,160);
        border: 1px solid rgba(35,42,53,200);
        border-radius: 4px;
        color: #A9B2BF;
        font-size: 11px;
        padding: 0 4px;
    }
    QComboBox:hover { background: rgba(35,42,53,200); color: #F2F4F7; }
    QComboBox::drop-down { border: none; width: 14px; }
    QComboBox::down-arrow { image: none; border: none; }
    QComboBox QAbstractItemView {
        background: #161B22; color: #C9D1D9; selection-background-color: #4C8DFF;
    }
"""

_CHECK_CSS = (
    "QCheckBox { color: #A9B2BF; background: transparent; spacing: 4px; }"
    "QCheckBox::indicator { width: 12px; height: 12px; }"
    "QCheckBox:hover { color: #F2F4F7; }"
)


class DragHandle(QWidget):
    """Top bar: row1=title+buttons, row2=checkboxes+combos."""

    settings_clicked = pyqtSignal()
    subtitle_clicked = pyqtSignal()
    click_through_toggled = pyqtSignal(bool)
    topmost_toggled = pyqtSignal(bool)
    auto_scroll_toggled = pyqtSignal(bool)
    taskbar_toggled = pyqtSignal(bool)
    target_language_changed = pyqtSignal(str)
    source_language_changed = pyqtSignal(str)
    model_changed = pyqtSignal(int)
    start_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    clear_clicked = pyqtSignal()
    hide_clicked = pyqtSignal()
    quit_clicked = pyqtSignal()
    mode_changed = pyqtSignal(str)  # "full" or "compact"
    position_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "full"
        self.setFixedHeight(62)
        self.setStyleSheet("background: rgba(60, 60, 80, 200); border-radius: 4px;")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 2, 8, 2)
        outer.setSpacing(2)

        # Row 1: drag title + action buttons
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(3)

        drag = _DragArea()
        drag.drag_finished.connect(self.position_changed)
        drag.setStyleSheet("background: transparent;")
        drag_layout = QHBoxLayout(drag)
        drag_layout.setContentsMargins(0, 0, 4, 0)
        drag_layout.setSpacing(6)

        title = QLabel("\u2630 LiveTranslate")
        title.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        title.setStyleSheet("color: #aaa; background: transparent;")
        drag_layout.addWidget(title)
        drag_layout.addStretch()
        row1.addWidget(drag, 1)

        def _btn(text, tip=None):
            b = QPushButton(text)
            b.setFixedHeight(20)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setFont(QFont("Consolas", 8))
            b.setStyleSheet(_BTN_CSS)
            if tip:
                b.setToolTip(tip)
            return b

        hide_btn = _btn(t("hide"))
        hide_btn.clicked.connect(self.hide_clicked.emit)
        row1.addWidget(hide_btn)

        self._subtitle_btn = _btn(t("subtitle"))
        self._subtitle_btn.clicked.connect(self.subtitle_clicked.emit)
        row1.addWidget(self._subtitle_btn)

        self._running = False
        self._start_stop_btn = _btn(t("paused"))
        self._start_stop_btn.clicked.connect(self._on_start_stop)
        row1.addWidget(self._start_stop_btn)

        self._clear_btn = _btn(t("clear"))
        self._clear_btn.clicked.connect(self.clear_clicked.emit)
        row1.addWidget(self._clear_btn)

        # Mode toggle button
        self._mode_btn = _btn(t("mode_full"))
        self._mode_btn.clicked.connect(self._toggle_mode)
        row1.addWidget(self._mode_btn)

        settings_btn = _btn(t("settings"))
        settings_btn.clicked.connect(self.settings_clicked.emit)
        row1.addWidget(settings_btn)

        quit_btn = _btn(t("quit"))
        quit_btn.setStyleSheet(
            _BTN_CSS.replace("rgba(22,27,34,160)", "rgba(90,35,35,180)").replace(
                "rgba(35,42,53,200)", "rgba(150,60,60,220)"
            )
        )
        quit_btn.clicked.connect(self.quit_clicked.emit)
        row1.addWidget(quit_btn)

        outer.addLayout(row1)

        # Row 2 area: checkboxes (row 2a) + model/lang combos (row 2b)
        self._row2_widget = QWidget()
        self._row2_widget.setStyleSheet("background: transparent;")
        row2_outer = QVBoxLayout(self._row2_widget)
        row2_outer.setContentsMargins(0, 0, 0, 0)
        row2_outer.setSpacing(4)

        # Row 2a: checkboxes
        row2a = QHBoxLayout()
        row2a.setContentsMargins(0, 0, 0, 0)
        row2a.setSpacing(8)  # §3.5.4: 8pt between the row-2 toggle group

        self._ct_check = QCheckBox(t("click_through"))
        self._ct_check.setFont(QFont("Consolas", 8))
        self._ct_check.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._ct_check.setStyleSheet(_CHECK_CSS)
        self._ct_check.toggled.connect(self.click_through_toggled.emit)
        row2a.addWidget(self._ct_check)

        self._topmost_check = QCheckBox(t("top_most"))
        self._topmost_check.setFont(QFont("Consolas", 8))
        self._topmost_check.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._topmost_check.setStyleSheet(_CHECK_CSS)
        self._topmost_check.setChecked(True)
        self._topmost_check.toggled.connect(self.topmost_toggled.emit)
        row2a.addWidget(self._topmost_check)

        self._auto_scroll = QCheckBox(t("auto_scroll"))
        self._auto_scroll.setFont(QFont("Consolas", 8))
        self._auto_scroll.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._auto_scroll.setStyleSheet(_CHECK_CSS)
        self._auto_scroll.setChecked(True)
        self._auto_scroll.toggled.connect(self.auto_scroll_toggled.emit)
        row2a.addWidget(self._auto_scroll)

        self._taskbar_check = QCheckBox(t("taskbar"))
        self._taskbar_check.setFont(QFont("Consolas", 8))
        self._taskbar_check.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._taskbar_check.setStyleSheet(_CHECK_CSS)
        self._taskbar_check.setChecked(False)
        self._taskbar_check.toggled.connect(self.taskbar_toggled.emit)
        row2a.addWidget(self._taskbar_check)

        row2a.addStretch()
        row2_outer.addLayout(row2a)

        # Row 2b: model + source language + target language combos (stretch to fill)
        row2b = QHBoxLayout()
        row2b.setContentsMargins(0, 0, 0, 0)
        row2b.setSpacing(8)  # §3.5.4: 8pt between the combos

        _lbl_css = "color: #888; background: transparent;"
        _lbl_font = QFont("Consolas", 8)
        _combo_font = QFont("Consolas", 8)

        model_lbl = QLabel(t("model_label"))
        model_lbl.setFont(_lbl_font)
        model_lbl.setStyleSheet(_lbl_css)
        row2b.addWidget(model_lbl)

        self._model_combo = QComboBox()
        self._model_combo.setFixedHeight(18)
        self._model_combo.setFont(_combo_font)
        self._model_combo.setStyleSheet(_COMBO_CSS)
        self._model_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._model_combo.currentIndexChanged.connect(self.model_changed.emit)
        row2b.addWidget(self._model_combo, 3)

        src_lbl = QLabel(t("source_label"))
        src_lbl.setFont(_lbl_font)
        src_lbl.setStyleSheet(_lbl_css)
        row2b.addWidget(src_lbl)

        self._source_lang = QComboBox()
        self._source_lang.setFixedHeight(18)
        self._source_lang.setFont(_combo_font)
        self._source_lang.setStyleSheet(_COMBO_CSS)
        self._source_lang.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for code, native in LANGUAGES:
            label = t("asr_lang_auto") if code == "auto" else native
            self._source_lang.addItem(f"{code} - {label}", code)
        self._source_lang.currentIndexChanged.connect(
            lambda idx: self.source_language_changed.emit(self._source_lang.currentData() or "auto")
        )
        row2b.addWidget(self._source_lang, 2)

        tgt_lbl = QLabel(t("target_label"))
        tgt_lbl.setFont(_lbl_font)
        tgt_lbl.setStyleSheet(_lbl_css)
        row2b.addWidget(tgt_lbl)

        self._target_lang = QComboBox()
        self._target_lang.setFixedHeight(18)
        self._target_lang.setFont(_combo_font)
        self._target_lang.setStyleSheet(_COMBO_CSS)
        self._target_lang.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for code, native in LANGUAGES:
            if code == "auto":
                continue
            self._target_lang.addItem(f"{code} - {native}", code)
        self._target_lang.currentIndexChanged.connect(
            lambda idx: self.target_language_changed.emit(self._target_lang.currentData() or "zh")
        )
        row2b.addWidget(self._target_lang, 2)

        row2_outer.addLayout(row2b)

        outer.addWidget(self._row2_widget)

    def _on_start_stop(self):
        if self._running:
            self.stop_clicked.emit()
        else:
            self.start_clicked.emit()

    _PAUSED_CSS = _BTN_CSS.replace("rgba(22,27,34,160)", "rgba(90,75,20,180)").replace(
        "color: #A9B2BF", "color: #DDB"
    )

    def set_target_language(self, lang: str):
        idx = self._target_lang.findData(lang)
        if idx >= 0:
            self._target_lang.blockSignals(True)
            self._target_lang.setCurrentIndex(idx)
            self._target_lang.blockSignals(False)

    def set_source_language(self, lang: str):
        idx = self._source_lang.findData(lang)
        if idx >= 0:
            self._source_lang.blockSignals(True)
            self._source_lang.setCurrentIndex(idx)
            self._source_lang.blockSignals(False)

    def set_models(self, models: list, active_index: int = 0):
        self._model_combo.blockSignals(True)
        self._model_combo.clear()
        for m in models:
            self._model_combo.addItem(m.get("name", m.get("model", "?")))
        if 0 <= active_index < self._model_combo.count():
            self._model_combo.setCurrentIndex(active_index)
        self._model_combo.blockSignals(False)

    @property
    def auto_scroll(self) -> bool:
        return self._auto_scroll.isChecked()

    def set_running(self, running: bool):
        self._running = running
        if running:
            self._start_stop_btn.setText(t("running"))
            self._start_stop_btn.setStyleSheet(_BTN_CSS)
        else:
            self._start_stop_btn.setText(t("paused"))
            self._start_stop_btn.setStyleSheet(self._PAUSED_CSS)

    def _toggle_mode(self):
        new_mode = "compact" if self._mode == "full" else "full"
        self._apply_mode(new_mode)
        self.mode_changed.emit(new_mode)

    def _apply_mode(self, mode: str):
        self._mode = mode
        compact = mode == "compact"
        self._row2_widget.setVisible(not compact)
        self._clear_btn.setVisible(not compact)
        self._subtitle_btn.setVisible(not compact)
        self._mode_btn.setText(t("mode_compact") if compact else t("mode_full"))
        self.setFixedHeight(24 if compact else 62)

    def set_mode(self, mode: str):
        if mode != self._mode:
            self._apply_mode(mode)

    def set_subtitle_checked(self, checked: bool):
        self._subtitle_btn.setStyleSheet(
            _BTN_CSS.replace("rgba(22,27,34,160)", "rgba(40,80,40,180)").replace(
                "rgba(35,42,53,200)", "rgba(80,140,80,220)"
            )
            if checked
            else _BTN_CSS
        )


class ErrorBanner(QWidget):
    """Slim warning bar under the header (plan §3.5.6 错误态 + §3.6 copy).

    Shows a classified translate error; clicking the diagnostics button
    routes the user to the network card, ✕ dismisses (auto-hides in 8s).
    """

    diagnostics_clicked = pyqtSignal()
    dismissed = pyqtSignal()

    # error: amber tint (§3.5.2 warning); info: neutral blue tint
    _STYLES: ClassVar[dict[str, str]] = {
        "error": (
            "QWidget#errorBanner { background: rgba(90,70,20,220); border-radius: 4px; }"
            "QLabel { background: transparent; }"
        ),
        "info": (
            "QWidget#errorBanner { background: rgba(30,60,90,220); border-radius: 4px; }"
            "QLabel { background: transparent; }"
        ),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("errorBanner")
        self.setStyleSheet(self._STYLES["error"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 6, 4)
        layout.setSpacing(6)

        icon = QLabel("⚠")
        icon.setStyleSheet("color: #D29922; font-weight: 600;")
        layout.addWidget(icon)

        self._label = QLabel("")
        self._label.setWordWrap(True)
        self._label.setStyleSheet("color: #F2F4F7;")
        layout.addWidget(self._label, 1)

        self._diag_btn = QPushButton(t("banner_open_diagnostics"))
        self._diag_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._diag_btn.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid rgba(210,153,34,120);"
            " border-radius: 4px; color: #D29922; padding: 2px 8px; font-size: 11px; }"
            "QPushButton:hover { background: rgba(210,153,34,40); }"
        )
        self._diag_btn.clicked.connect(self.diagnostics_clicked.emit)
        layout.addWidget(self._diag_btn)

        dismiss = QPushButton("✕")
        dismiss.setToolTip(t("banner_dismiss"))
        dismiss.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        dismiss.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #A9B2BF;"
            " padding: 0 4px; }"
            "QPushButton:hover { color: #F2F4F7; }"
        )
        dismiss.clicked.connect(self.dismissed.emit)
        layout.addWidget(dismiss)

        self._auto_hide = QTimer(self)
        self._auto_hide.setSingleShot(True)
        self._auto_hide.setInterval(8000)
        self._auto_hide.timeout.connect(self.hide)

        self.hide()

    def show_text(self, text: str, kind: str = "error") -> None:
        self.setStyleSheet(self._STYLES.get(kind, self._STYLES["error"]))
        self._label.setText(text)
        self.show()
        self._auto_hide.start()


class SubtitleOverlay(QWidget):
    """Chat-style overlay window for displaying live transcription."""

    add_message_signal = pyqtSignal(int, str, str, str, float)
    update_translation_signal = pyqtSignal(int, str, float)
    update_streaming_signal = pyqtSignal(int, str)
    clear_signal = pyqtSignal()
    # Monitor signals (thread-safe)
    update_monitor_signal = pyqtSignal(float, float, object)
    update_stats_signal = pyqtSignal(int, int, int, int, float)
    update_asr_device_signal = pyqtSignal(str)

    settings_requested = pyqtSignal()
    target_language_changed = pyqtSignal(str)
    source_language_changed = pyqtSignal(str)
    model_switch_requested = pyqtSignal(int)
    start_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    hide_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    subtitle_toggled = pyqtSignal()
    mode_changed = pyqtSignal(str)  # "full" or "compact"
    position_changed = pyqtSignal()
    error_banner_signal = pyqtSignal(str)  # thread-safe banner update
    error_banner_clicked = pyqtSignal()
    info_banner_signal = pyqtSignal(str)  # neutral notices (e.g. no tray)
    # Re-exported header checkbox toggles (tray menu subscribes to these
    # instead of reaching into the private DragHandle).
    click_through_toggled = pyqtSignal(bool)
    topmost_toggled = pyqtSignal(bool)
    auto_scroll_toggled = pyqtSignal(bool)
    taskbar_toggled = pyqtSignal(bool)

    def __init__(self, config):
        super().__init__()
        self._config = config
        self._messages = {}
        self._max_messages = 50
        self._click_through = False
        self._height_before_compact = None
        self._mode_anim = None
        self._reduce_motion = False
        # Per-overlay theme state (was ChatMessage class state before)
        self._style = dict(DEFAULT_STYLE)
        self._compact_mode = False
        self._pos_save_timer = QTimer(self)
        self._pos_save_timer.setSingleShot(True)
        self._pos_save_timer.setInterval(500)
        self._pos_save_timer.timeout.connect(lambda: self.position_changed.emit())
        self._last_saved_geo = None
        self._setup_ui()

        self.add_message_signal.connect(self._on_add_message)
        self.update_translation_signal.connect(self._on_update_translation)
        self.update_streaming_signal.connect(self._on_update_streaming)
        self.clear_signal.connect(self._on_clear)
        self.update_monitor_signal.connect(self._on_update_monitor)
        self.update_stats_signal.connect(self._on_update_stats)
        self.update_asr_device_signal.connect(self._on_update_asr_device)

    def _setup_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowTitle("LiveTranslate")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry()
        width = 620
        height = 500
        x = geo.right() - width - 20
        y = geo.bottom() - height - 60
        self.setGeometry(x, y, width, height)
        self.setMinimumSize(480, 200)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self._container = QWidget()
        self._container.setStyleSheet(
            "background-color: rgba(15, 15, 25, 200); border-radius: 8px;"
        )

        container_layout = QVBoxLayout(self._container)
        container_layout.setContentsMargins(4, 4, 4, 4)
        container_layout.setSpacing(0)

        # Drag handle
        self._handle = DragHandle()
        self._handle.settings_clicked.connect(self.settings_requested.emit)
        self._handle.subtitle_clicked.connect(self.subtitle_toggled.emit)
        self._handle.click_through_toggled.connect(self._set_click_through)
        self._handle.topmost_toggled.connect(self._set_topmost)
        self._handle.taskbar_toggled.connect(self._set_taskbar)
        # Forward header checkbox toggles for external consumers (tray menu).
        self._handle.click_through_toggled.connect(self.click_through_toggled.emit)
        self._handle.topmost_toggled.connect(self.topmost_toggled.emit)
        self._handle.auto_scroll_toggled.connect(self.auto_scroll_toggled.emit)
        self._handle.taskbar_toggled.connect(self.taskbar_toggled.emit)
        self._handle.target_language_changed.connect(self.target_language_changed.emit)
        self._handle.source_language_changed.connect(self.source_language_changed.emit)
        self._handle.model_changed.connect(self.model_switch_requested.emit)
        self._handle.start_clicked.connect(self.start_requested.emit)
        self._handle.stop_clicked.connect(self.stop_requested.emit)
        self._handle.hide_clicked.connect(self.hide_requested.emit)
        self._handle.clear_clicked.connect(self._on_clear)
        self._handle.quit_clicked.connect(self.quit_requested.emit)
        self._handle.mode_changed.connect(self._on_mode_changed)
        self._handle.position_changed.connect(self.position_changed)
        container_layout.addWidget(self._handle)

        # Monitor bar (collapsible)
        self._monitor = MonitorBar()
        container_layout.addWidget(self._monitor)

        # Error banner (plan §3.5.6: top-of-window, not a modal)
        self._error_banner = ErrorBanner()
        self._error_banner.diagnostics_clicked.connect(self.error_banner_clicked.emit)
        self._error_banner.dismissed.connect(self._error_banner.hide)
        container_layout.addWidget(self._error_banner)
        self.error_banner_signal.connect(self._on_error_banner)
        self.info_banner_signal.connect(self._on_info_banner)

        # Scroll area
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setStyleSheet("""
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical {
                width: 6px; background: transparent;
            }
            QScrollBar::handle:vertical {
                background: rgba(255,255,255,60); border-radius: 3px;
                min-height: 20px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
        """)

        self._msg_container = QWidget()
        self._msg_container.setStyleSheet("background: transparent;")
        self._msg_layout = QVBoxLayout(self._msg_container)
        self._msg_layout.setContentsMargins(0, 0, 0, 0)
        self._msg_layout.setSpacing(2)
        self._msg_layout.addStretch()

        # Empty-state guide (plan §3.5.6): branch A = translation not
        # configured, branch B = listening but nothing recognized.
        self._empty_guide = QLabel("")
        self._empty_guide.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_guide.setWordWrap(True)
        self._empty_guide.setStyleSheet("color: #9AA3B2; background: transparent; padding: 12px;")
        self._empty_guide.linkActivated.connect(self.empty_guide_activated)
        self._empty_guide.hide()
        self._msg_layout.insertWidget(0, self._empty_guide)

        self._scroll.setWidget(self._msg_container)
        container_layout.addWidget(self._scroll)

        grip_row = QHBoxLayout()
        grip_row.addStretch()
        self._grip = QSizeGrip(self)
        self._grip.setFixedSize(16, 16)
        self._grip.setStyleSheet("background: transparent;")
        grip_row.addWidget(self._grip)
        container_layout.addLayout(grip_row)

        main_layout.addWidget(self._container)

        # UI-7: the click-through poller only runs while click-through is
        # enabled (50ms SetWindowLongW churn was happening even when off).
        self._ct_timer = QTimer(self)
        self._ct_timer.timeout.connect(self._check_click_through)
        self._ct_timer.setInterval(50)
        self._ct_active = False  # last applied Win32 style state

    def _schedule_pos_save(self):
        if not self.isVisible():
            return
        geo = (self.x(), self.y(), self.width(), self.height())
        if geo != self._last_saved_geo:
            self._last_saved_geo = geo
            self._pos_save_timer.start()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._schedule_pos_save()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_pos_save()

    def set_running(self, running: bool):
        self._handle.set_running(running)

    def _set_topmost(self, enabled: bool):
        flags = self.windowFlags()
        if enabled:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()

    def _set_taskbar(self, enabled: bool):
        flags = self.windowFlags()
        if enabled:
            flags &= ~Qt.WindowType.Tool
        else:
            flags |= Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.show()

    def _set_click_through(self, enabled: bool):
        self._click_through = enabled
        if enabled:
            # Immediate apply + keep polling only while active.
            self._ct_active = False
            self._check_click_through()
            if not self._ct_timer.isActive():
                self._ct_timer.start()
        else:
            self._ct_timer.stop()
            self._ct_active = False
            winutil.clear_click_through(self)

    def _check_click_through(self):
        if not self._click_through:
            return
        cursor = QCursor.pos()
        local = self.mapFromGlobal(cursor)

        scroll_top = self._scroll.mapTo(self, QPoint(0, 0)).y()
        in_header = 0 <= local.x() <= self.width() and 0 <= local.y() < scroll_top

        # Dirty-flag: only touch the native style when the desired state
        # actually changed — SetWindowLongW on every 50ms tick was churn.
        desired = not in_header
        if desired == self._ct_active:
            return
        self._ct_active = desired
        if in_header:
            winutil.clear_click_through(self)
        else:
            winutil.set_click_through(self, "all")

    def _on_mode_changed(self, mode: str):
        compact = mode == "compact"
        self._monitor.setVisible(not compact)
        self._compact_mode = compact
        for msg in self._messages.values():
            msg.set_compact(compact)
        self.mode_changed.emit(mode)

        # Animate window height (instant when reduced motion is on)
        if self._mode_anim and self._mode_anim.state() != QPropertyAnimation.State.Stopped:
            self._mode_anim.stop()

        if self._reduce_motion:
            if compact:
                self._height_before_compact = self.height()
                target_h = self.minimumHeight()
            else:
                target_h = self._height_before_compact or 500
            self.resize(self.width(), target_h)
            return

        if compact:
            self._height_before_compact = self.height()
            target_h = self.minimumHeight()
        else:
            target_h = self._height_before_compact or 500

        actual_h = self.frameGeometry().height()
        if abs(actual_h - target_h) < 10:
            self.resize(self.width(), target_h)
        else:
            anim = QPropertyAnimation(self, b"size")
            anim.setDuration(200)
            anim.setStartValue(QSize(self.width(), actual_h))
            anim.setEndValue(QSize(self.width(), target_h))
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._mode_anim = anim
            anim.start()

    def set_mode(self, mode: str):
        self._handle.set_mode(mode)

    def set_reduce_motion(self, enabled: bool):
        """Skip the compact/full resize transition (plan §3.5: respect
        reduced motion; animations are decoration, never information)."""
        self._reduce_motion = bool(enabled)

    def set_subtitle_checked(self, checked: bool):
        self._handle.set_subtitle_checked(checked)

    # --- Public checkbox setters (tray sync; blockSignals guards echo) ---

    @staticmethod
    def _set_check_quietly(check, value):
        check.blockSignals(True)
        check.setChecked(value)
        check.blockSignals(False)

    def set_click_through_checked(self, value: bool):
        self._set_check_quietly(self._handle._ct_check, value)

    def set_topmost_checked(self, value: bool):
        self._set_check_quietly(self._handle._topmost_check, value)

    def set_auto_scroll_checked(self, value: bool):
        self._set_check_quietly(self._handle._auto_scroll, value)

    def set_taskbar_checked(self, value: bool):
        self._set_check_quietly(self._handle._taskbar_check, value)

    def message_count(self) -> int:
        return len(self._messages)

    @pyqtSlot(float, float, object)
    def _on_update_monitor(self, rms: float, vad_conf: float, mic_rms):
        self._monitor.update_audio(rms, vad_conf, mic_rms)

    @pyqtSlot(int, int, int, int, float)
    def _on_update_stats(self, asr_count, tl_count, prompt_tokens, completion_tokens, cost):
        self._monitor.update_pipeline_stats(
            asr_count, tl_count, prompt_tokens, completion_tokens, cost
        )

    @pyqtSlot(str)
    def _on_update_asr_device(self, device: str):
        self._monitor.update_asr_device(device)

    @pyqtSlot(int, str, str, str, float)
    def _on_add_message(self, msg_id, timestamp, original, source_lang, asr_ms):
        msg = ChatMessage(
            msg_id,
            timestamp,
            original,
            source_lang,
            asr_ms,
            style=self._style,
            compact=self._compact_mode,
        )
        self._messages[msg_id] = msg
        self._msg_layout.addWidget(msg)

        if len(self._messages) > self._max_messages:
            oldest_id = min(self._messages.keys())
            old_msg = self._messages.pop(oldest_id)
            self._msg_layout.removeWidget(old_msg)
            old_msg.deleteLater()

        self._empty_guide.hide()
        QTimer.singleShot(50, self._scroll_to_bottom)

    @pyqtSlot(int, str, float)
    def _on_update_translation(self, msg_id, translated, translate_ms):
        msg = self._messages.get(msg_id)
        if msg:
            msg.set_translation(translated, translate_ms)
            QTimer.singleShot(50, self._scroll_to_bottom)

    def _on_update_streaming(self, msg_id, partial_text):
        msg = self._messages.get(msg_id)
        if msg:
            msg.update_streaming(partial_text)

    @pyqtSlot()
    def _on_clear(self):
        for msg in self._messages.values():
            self._msg_layout.removeWidget(msg)
            msg.deleteLater()
        self._messages.clear()
        # The app re-decides whether an empty guide applies after a clear.

    def _scroll_to_bottom(self):
        if not self._handle.auto_scroll:
            return
        sb = self._scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def apply_style(self, style: dict):
        s = migrate_style(style)
        # Container background
        bg_rgba = hex_to_rgba(s["bg_color"], s["bg_opacity"])
        self._container.setStyleSheet(
            f"background-color: {bg_rgba}; border-radius: {s['border_radius']}px;"
        )
        # Header background
        hdr_rgba = hex_to_rgba(s["header_color"], s["header_opacity"])
        self._handle.setStyleSheet(f"background: {hdr_rgba}; border-radius: 4px;")
        # Window opacity
        self.setWindowOpacity(s["window_opacity"] / 100.0)
        # Update all existing messages
        self._style = s
        for msg in self._messages.values():
            msg.apply_style(s)

    def export_messages(self, mode: str, parent=None):
        """Export captured messages to a .txt file.

        mode: "original" | "translation" | "both"
        """
        if not self._messages:
            QMessageBox.information(parent or self, "LiveTranslate", t("export_empty"))
            return

        from datetime import datetime

        suffix = {"original": "original", "translation": "translation", "both": "all"}.get(
            mode, "all"
        )
        default_name = f"livetrans_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{suffix}.txt"
        path, _ = QFileDialog.getSaveFileName(
            parent or self,
            t("export_dialog_title"),
            default_name,
            t("export_filter"),
        )
        if not path:
            return

        lines = []
        for msg_id in sorted(self._messages.keys()):
            msg = self._messages[msg_id]
            ts = msg._timestamp
            orig = msg._original or ""
            trans = msg._translated or ""
            if mode == "original":
                lines.append(f"[{ts}] {orig}")
            elif mode == "translation":
                if trans:
                    lines.append(f"[{ts}] {trans}")
            else:
                lines.append(f"[{ts}] {orig}")
                if trans:
                    lines.append(f"  -> {trans}")
                lines.append("")

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines).rstrip() + "\n")
        except OSError as e:
            QMessageBox.critical(
                parent or self,
                "LiveTranslate",
                t("export_failed").format(error=str(e)),
            )

    # Thread-safe public API
    def add_message(self, msg_id, timestamp, original, source_lang, asr_ms):
        self.add_message_signal.emit(msg_id, timestamp, original, source_lang, asr_ms)

    def update_translation(self, msg_id, translated, translate_ms):
        self.update_translation_signal.emit(msg_id, translated, translate_ms)

    def show_error(self, text: str):
        """Show a classified error in the banner (thread-safe entry)."""
        self.error_banner_signal.emit(text)

    def show_info(self, text: str):
        """Show a neutral notice in the banner (thread-safe entry)."""
        self.info_banner_signal.emit(text)

    @pyqtSlot(str)
    def _on_error_banner(self, text: str):
        self._error_banner.show_text(text)

    @pyqtSlot(str)
    def _on_info_banner(self, text: str):
        self._error_banner.show_text(text, kind="info")

    def update_streaming(self, msg_id, partial_text):
        self.update_streaming_signal.emit(msg_id, partial_text)

    def update_monitor(self, rms, vad_conf, mic_rms=None):
        self.update_monitor_signal.emit(rms, vad_conf, mic_rms)

    def update_stats(self, asr_count, tl_count, prompt_tokens, completion_tokens, cost=0.0):
        self.update_stats_signal.emit(asr_count, tl_count, prompt_tokens, completion_tokens, cost)

    def update_asr_device(self, device: str):
        self.update_asr_device_signal.emit(device)

    def set_target_language(self, lang: str):
        self._handle.set_target_language(lang)

    def set_source_language(self, lang: str):
        self._handle.set_source_language(lang)

    def set_models(self, models: list, active_index: int = 0):
        self._handle.set_models(models, active_index)

    def clear(self):
        self.clear_signal.emit()

    # -- empty-state guide (plan §3.5.6) ------------------------------------

    def show_empty_guide(self, kind: str) -> None:
        """kind: 'translation' (configure API), 'no-audio' (diagnose) or
        'idle' (normal hint; fades out after 8s per §3.5.6)."""
        if self._messages:
            return
        if kind == "translation":
            text = (
                t("empty_guide_translation")
                + ' <a href="translation">'
                + t("empty_guide_translation_link")
                + "</a>"
            )
        elif kind == "no-audio":
            text = (
                t("empty_guide_no_audio")
                + ' <a href="diagnostics">'
                + t("empty_guide_diagnostics_link")
                + "</a>"
            )
        else:
            text = t("empty_guide_idle")
        self._empty_guide.setText(text)
        self._empty_guide.show()
        if kind == "idle":
            QTimer.singleShot(8000, self._fade_out_empty_guide)

    def _fade_out_empty_guide(self) -> None:
        if not self._empty_guide.isVisible():
            return
        if self._reduce_motion:
            self._empty_guide.hide()
            return
        effect = QGraphicsOpacityEffect(self._empty_guide)
        self._empty_guide.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(300)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)

        def _finish() -> None:
            self._empty_guide.hide()
            self._empty_guide.setGraphicsEffect(None)

        anim.finished.connect(_finish)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def hide_empty_guide(self) -> None:
        self._empty_guide.hide()

    # Emitted when the user clicks a guide link; the shell routes
    # 'translation' -> settings, 'diagnostics' -> diagnostics dialog.
    empty_guide_activated = pyqtSignal(str)
