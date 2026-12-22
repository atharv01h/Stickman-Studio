"""
Main Window - Primary application window for Stickman Studio.
Clean, modern, dark-themed UI optimized for one-click offline video creation.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine.scene_planner import ScenePlanner
from styles.style_packs import resolve_style_pack
from ui.batch_queue_panel import BatchQueuePanel
from ui.brand_kit_dialog import BrandKitDialog
from ui.cis_mode_panel import CISModePanel
from ui.dual_script_editor import DualVoiceScriptEditor
from ui.preview_player import PreviewPlayer
from ui.progress_dialog import ProgressDialog
from ui.settings_dialog import SettingsDialog
from ui.storyboard_dialog import StoryboardDialog
from ui.style_cards import StyleSelector
from ui.voice_panel import VoicePanel
from utils.security_utils import atomic_write_json
from utils.system_info import get_system_summary
from utils.version import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)

PREMIUM_STYLESHEET = """
/* ── Base ── */
QMainWindow { background: #0A0E17; }
QWidget {
    background: #0A0E17;
    color: #E2E8F0;
    font-family: 'Segoe UI', system-ui, sans-serif;
    font-size: 13px;
}

/* ── Cards / Frames ── */
QFrame#card {
    background: #111726;
    border: 1px solid #1F2C42;
    border-radius: 14px;
    padding: 14px;
}

/* ── Buttons – default ── */
QPushButton {
    background: #182235;
    color: #CBD5E1;
    border: 1px solid #24334C;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
}
QPushButton:hover {
    background: #202D45;
    border-color: #38BDF8;
    color: #F8FAFC;
}
QPushButton:pressed { background: #0E1624; }
QPushButton:disabled { background: #101622; color: #475569; border-color: #1A2434; }

/* ── Primary CTA ── */
QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7C3AED, stop:0.5 #6366F1, stop:1 #2563EB);
    color: #FFFFFF;
    border: 1px solid #8B5CF6;
    border-radius: 12px;
    padding: 14px 28px;
    font-size: 15px;
    font-weight: 700;
    min-height: 52px;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #8B5CF6, stop:0.5 #7C3AED, stop:1 #3B82F6);
    border-color: #A78BFA;
    color: #FFFFFF;
}
QPushButton#primary:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6D28D9, stop:1 #1D4ED8);
}
QPushButton#primary:disabled {
    background: #161E2E;
    border-color: #243044;
    color: #64748B;
}

/* ── Secondary ── */
QPushButton#secondary {
    background: #0E1A2B;
    border: 1px solid #0284C7;
    color: #38BDF8;
    font-weight: 600;
    padding: 10px 18px;
    border-radius: 9px;
}
QPushButton#secondary:hover {
    background: #12253E;
    border-color: #38BDF8;
    color: #FFFFFF;
}

/* ── Pill Toggle buttons ── */
QPushButton#pill {
    background: #131A2B;
    color: #94A3B8;
    border: 1px solid #24334C;
    border-radius: 16px;
    padding: 6px 16px;
    font-size: 12px;
}
QPushButton#pill:hover { background: #1E293B; color: #E2E8F0; }
QPushButton#pill:checked {
    background: #7C3AED;
    color: white;
    border-color: #7C3AED;
    font-weight: bold;
}

/* ── Inputs ── */
QTextEdit, QLineEdit, QSpinBox {
    background: #090E18;
    border: 1px solid #202D42;
    border-radius: 9px;
    color: #F1F5F9;
    padding: 10px;
    selection-background-color: #7C3AED;
}
QTextEdit:focus, QLineEdit:focus, QSpinBox:focus {
    border: 1px solid #38BDF8;
    background: #0A0F1A;
}
QSpinBox::up-button, QSpinBox::down-button {
    background: #182235;
    border: none;
    width: 18px;
}

/* ── ComboBox ── */
QComboBox {
    background: #141D2C;
    border: 1px solid #223147;
    border-radius: 8px;
    color: #F1F5F9;
    padding: 7px 12px;
}
QComboBox:hover { border-color: #38BDF8; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { width: 10px; height: 10px; }
QComboBox QAbstractItemView {
    background: #111726;
    color: #F1F5F9;
    border: 1px solid #26364F;
    border-radius: 8px;
    selection-background-color: #7C3AED;
    outline: none;
}

/* ── Sliders ── */
QSlider::groove:horizontal {
    background: #1E293B;
    height: 5px;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #8B5CF6;
    width: 16px;
    height: 16px;
    border-radius: 8px;
    margin: -6px 0;
    border: 2px solid #C4B5FD;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7C3AED, stop:1 #06B6D4);
    height: 5px;
    border-radius: 3px;
}

/* ── Labels ── */
QLabel#header {
    font-size: 21px;
    font-weight: bold;
    color: #F8FAFC;
}
QLabel#section {
    font-size: 13px;
    font-weight: bold;
    color: #22D3EE;
    margin-top: 6px;
}

/* ── Scroll ── */
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical {
    background: #080C14;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #24334A;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #38BDF8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }

/* ── Tabs ── */
QTabWidget::pane {
    border: 1px solid #202D42;
    background: #0D1320;
    border-radius: 12px;
    padding: 8px;
}
QTabBar::tab {
    background: #080C14;
    color: #94A3B8;
    padding: 10px 20px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    margin-right: 4px;
    font-size: 12px;
}
QTabBar::tab:selected {
    background: #131A2B;
    color: #F8FAFC;
    border-bottom: 2px solid #06B6D4;
    font-weight: bold;
}
QTabBar::tab:hover:!selected { background: #111827; color: #E2E8F0; }

/* ── GroupBox ── */
QGroupBox {
    border: 1px solid #202D42;
    border-radius: 10px;
    margin-top: 14px;
    padding-top: 10px;
    color: #94A3B8;
    font-weight: bold;
    font-size: 11px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    color: #94A3B8;
}

/* ── Radio Button ── */
QRadioButton { color: #CBD5E1; spacing: 6px; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 7px; border: 2px solid #334155; }
QRadioButton::indicator:checked { background: #7C3AED; border-color: #7C3AED; }

/* ── Status Bar ── */
QStatusBar {
    background: #070B12;
    color: #94A3B8;
    border-top: 1px solid #182233;
    font-size: 11px;
}

/* ── Splitter ── */
QSplitter::handle { background: #182233; }
QSplitter::handle:hover { background: #8B5CF6; }

/* ── Mode Switcher ── */
QFrame#modeSwitcher {
    background: #0A0F19;
    border: 1px solid #1E2B3E;
    border-radius: 12px;
    padding: 4px;
}
QPushButton#modeBtn {
    background: transparent;
    color: #8C9BB4;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 8px;
    font-size: 12px;
    font-weight: 600;
    min-width: 0px;
}
QPushButton#modeBtn:hover {
    background: #162032;
    color: #F1F5F9;
}
QPushButton#modeBtn:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #4F46E5);
    color: #FFFFFF;
    border: 1px solid #8B5CF6;
    font-weight: 700;
}
QPushButton#modeBtn[data-cis="true"]:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F43F5E, stop:1 #E11D48);
    color: #FFFFFF;
    border: 1px solid #FB7185;
    font-weight: 700;
}
"""


class GenerationThread(QThread):
    """Runs VideoPipeline.generate_video() in a background thread."""

    stage_updated = Signal(str, int)
    log_added = Signal(str)
    completed = Signal(bool, str)

    def __init__(self, pipeline, params: dict) -> None:
        super().__init__()
        self.pipeline = pipeline
        self.params = params

    def run(self) -> None:
        try:
            out = self.pipeline.generate_video(
                self.params,
                progress_callback=lambda stage, pct: self.stage_updated.emit(stage, pct),
                log_callback=lambda msg: self.log_added.emit(msg),
            )
            if out and os.path.exists(out):
                self.completed.emit(True, out)
            else:
                self.completed.emit(False, "")
        except Exception as exc:
            logger.exception("GenerationThread error: %s", exc)
            self.log_added.emit(f"Fatal error: {exc}")
            self.completed.emit(False, "")


class ScriptWorkerThread(QThread):
    """Runs LLM script generation / improvement / shortening without freezing UI."""

    finished_text = Signal(str)

    def __init__(self, fn) -> None:
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        try:
            res = self.fn()
            self.finished_text.emit(res or "")
        except Exception as exc:
            logger.error("ScriptWorkerThread error: %s", exc)
            self.finished_text.emit("")


class _StatusCheckWorker(QThread):
    """Polls system RAM/VRAM and embedded GGUF LLM availability off the UI thread."""

    status_ready = Signal(str)

    def __init__(self, llm, tts, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._llm = llm
        self._tts = tts

    def run(self) -> None:
        try:
            sys_info = get_system_summary()
            avail_ram_gb = sys_info["available_ram_mb"] / 1024.0
            total_ram_gb = sys_info["total_ram_mb"] / 1024.0
            free_vram_mb = sys_info["free_vram_mb"]

            if self._llm.is_available():
                model = self._llm.default_model or self._llm.get_recommended_model()
                loc = self._llm.get_model_run_location()
                ai_status = f"🟢 Embedded LLM  {model} ({loc})"
            else:
                ai_status = "🟢 In-Process AI Director (No GGUF Loaded)"

            gpu_name = sys_info.get("gpu_name") or "Unknown GPU"
            gpu_str = f"GPU: {gpu_name}" if sys_info.get("has_gpu") else "CPU Encoding"

            voices_cnt = len(self._tts.get_available_voices())
            langs = ",".join(self._tts.get_supported_languages())
            msg = (
                f"Studio • Atharv Hatwar  |  🎨 1000+ Universal Visuals  |  {gpu_str}  |  "
                f"VRAM: {free_vram_mb} MB free  |  "
                f"RAM: {avail_ram_gb:.1f}/{total_ram_gb:.1f} GB  |  {ai_status}  |  "
                f"Voices: {voices_cnt} ({langs})"
            )
            self.status_ready.emit(msg)
        except Exception as exc:
            logger.debug("StatusCheckWorker error: %s", exc)


class MainWindow(QMainWindow):
    """Primary desktop interface for Stickman Studio."""

    def __init__(
        self,
        config_manager,
        llm_manager,
        tts_manager,
        pipeline,
        parent: Optional[QWidget] = None,
        allow_startup_prompts: bool = True,
    ) -> None:
        super().__init__(parent)
        self._allow_startup_prompts = bool(allow_startup_prompts)
        self.config = config_manager
        self.llm = llm_manager
        self.tts = tts_manager
        self.pipeline = pipeline
        self.planner = ScenePlanner(llm_manager)

        self._gen_thread: Optional[GenerationThread] = None
        self._script_thread: Optional[ScriptWorkerThread] = None
        self._preview_worker: Optional[ScriptWorkerThread] = None
        self._storyboard_worker: Optional[QThread] = None
        self._status_worker: Optional[_StatusCheckWorker] = None
        self._progress_dlg: Optional[ProgressDialog] = None
        self._custom_music_path: str = ""
        self._highlight_color: str = str(self.config.get("caption_highlight_color", ""))
        self._last_params: Optional[dict] = None
        self._last_output_path: str = ""
        self._edited_scenes: list[dict[str, Any]] = []
        self._scenes_source_fingerprint: tuple[str, str] = ("", "")
        self._current_project_path: Optional[Path] = None
        self._recoverable_session: Optional[dict[str, Any]] = None
        self._projects_dir = Path(self.config.get_projects_dir())
        self._projects_dir.mkdir(parents=True, exist_ok=True)
        self._cis_mode_active: bool = False

        self.setWindowTitle("Stickman Studio • Created by Atharv Hatwar")
        self.setMinimumSize(780, 620)
        self.setStyleSheet(PREMIUM_STYLESHEET)

        # Debounce script length recalculations so fast typing never stutters
        self._script_len_timer = QTimer(self)
        self._script_len_timer.setSingleShot(True)
        self._script_len_timer.setInterval(120)
        self._script_len_timer.timeout.connect(self._check_script_length)

        self._setup_ui()
        self._connect_signals()
        self._setup_shortcuts()
        self._populate_voices()
        self._load_settings()
        if hasattr(self.tts, "set_pronunciation_map"):
            self.tts.set_pronunciation_map(self.config.get("pronunciation_glossary", {}))
        self._refresh_recent_projects()

        # Defer network/system status check cleanly to background thread right after show
        self._status_bar.showMessage("🟢 Stickman Studio Ready • Checking local AI engines…")
        self._startup_status = QTimer(self)
        self._startup_status.setSingleShot(True)
        self._startup_status.timeout.connect(self._check_ai_status)
        self._startup_status.start(80)
        self._startup_update = QTimer(self)
        self._startup_update.setSingleShot(True)
        self._startup_update.timeout.connect(self._maybe_check_updates_weekly)
        if bool(self.config.get("check_updates_on_startup", False)):
            self._startup_update.start(2500)

        # Refresh status periodically without blocking UI (TTL-cached GPU probe inside system_info)
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._check_ai_status)
        self._status_timer.start(60000)

        # Periodic atomic project autosave & crash recovery initialization
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._autosave_session)
        self._autosave_timer.start(45000)
        self._check_crash_recovery_startup()

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.cleanup_workers)

    def _setup_shortcuts(self) -> None:
        """Register accessible keyboard shortcuts for core studio actions."""
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(lambda: self._on_generate_clicked(preview_mode=False))
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save_current_project)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self).activated.connect(self._open_storyboard_editor)
        QShortcut(QKeySequence("Ctrl+B"), self).activated.connect(lambda: self._batch_panel.add_current_project())
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(self.show_settings)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _make_section_header(self, text: str, color: str = "#38BDF8") -> QWidget:
        """Return a QWidget with a sleek 4px colored pill bar + bold section label."""
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        h = QHBoxLayout(container)
        h.setContentsMargins(0, 6, 0, 2)
        h.setSpacing(8)

        bar = QFrame()
        bar.setFixedSize(4, 18)
        bar.setStyleSheet(f"background: {color}; border-radius: 2px;")
        h.addWidget(bar)

        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #F8FAFC; font-size: 13px; font-weight: 700; background: transparent;"
        )
        h.addWidget(lbl)
        h.addStretch()
        return container

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 8)
        root.setSpacing(10)

        # ---- Top Header Bar (Responsive 2-tier layout so tools never clip off-screen) ----
        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        title_lbl = QLabel("🎬  Stickman Studio")
        title_lbl.setObjectName("header")
        header_row.addWidget(title_lbl)

        creator_badge = QLabel("Created by Atharv Hatwar")
        creator_badge.setStyleSheet(
            "background: #1C2333; color: #A78BFA; border: 1px solid #7C3AED; "
            "border-radius: 12px; padding: 3px 10px; font-size: 11px; font-weight: bold;"
        )
        header_row.addWidget(creator_badge)

        badge = QLabel("100% Local • No Cloud")
        badge.setStyleSheet(
            "background: #161B22; color: #06B6D4; border: 1px solid #30363D; "
            "border-radius: 12px; padding: 3px 10px; font-size: 11px;"
        )
        header_row.addWidget(badge)
        header_row.addStretch()
        root.addLayout(header_row)

        tools_row = QHBoxLayout()
        tools_row.setSpacing(6)
        tools_row.addWidget(QLabel("Recent:"))
        self._recent_combo = QComboBox()
        self._recent_combo.setMinimumWidth(140)
        self._recent_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self._recent_combo.setMinimumContentsLength(10)
        self._recent_combo.addItem("— Select recent project —", "")
        tools_row.addWidget(self._recent_combo, stretch=1)

        self._save_proj_btn = QPushButton("💾 Save")
        self._save_proj_btn.setToolTip("Save current script & storyboard project atomically (Ctrl+S)")
        self._save_proj_btn.clicked.connect(self.save_current_project)
        tools_row.addWidget(self._save_proj_btn)

        self._brand_btn = QPushButton("🎨 Brand Kit")
        self._brand_btn.setToolTip("Configure creator watermark handle and custom brand palette")
        self._brand_btn.clicked.connect(self._open_brand_kit)
        tools_row.addWidget(self._brand_btn)

        self._tools_btn = QPushButton("🧰 Tools")
        self._tools_btn.setToolTip("Creator Tools: thumbnail compositor, short highlights, hooks, retention estimate, transparent/PNG export & pronunciation")
        self._tools_btn.clicked.connect(self._open_creator_tools)
        tools_row.addWidget(self._tools_btn)

        self._settings_btn = QPushButton("⚙️ Settings")
        tools_row.addWidget(self._settings_btn)

        self._maint_btn = QPushButton("🛠 Repair")
        self._maint_btn.setToolTip("System diagnostics, dependency repair, and software updates")
        self._maint_btn.clicked.connect(self._show_maintenance_menu)
        tools_row.addWidget(self._maint_btn)

        self._about_btn = QPushButton("ℹ️ About")
        self._about_btn.setStyleSheet(
            "QPushButton { background: #1C2333; color: #A78BFA; border: 1px solid #7C3AED; "
            "border-radius: 6px; padding: 5px 8px; font-size: 11px; font-weight: bold; } "
            "QPushButton:hover { background: #7C3AED; color: white; }"
        )
        self._about_btn.clicked.connect(self._show_about_dialog)
        tools_row.addWidget(self._about_btn)
        _tb_qss = (
            "QPushButton { background: #182235; color: #CBD5E1; border: 1px solid #24334C; "
            "border-radius: 6px; padding: 5px 8px; font-size: 11px; } "
            "QPushButton:hover { background: #202D45; border-color: #38BDF8; color: #F8FAFC; }"
        )
        for _tb in (self._save_proj_btn, self._brand_btn, self._tools_btn, self._settings_btn, self._maint_btn):
            _tb.setStyleSheet(_tb_qss)
        root.addLayout(tools_row)

        # Thin separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #21262D; background: #21262D; max-height: 1px;")
        root.addWidget(sep)

        # ---- Main Split Body ----
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(5)
        splitter.setChildrenCollapsible(False)

        # Left Panel (Scrollable Creation Controls + Sticky Action Footer)
        left_panel = QWidget()
        left_panel.setMinimumWidth(385)
        left_panel.setMaximumWidth(500)
        lp_v = QVBoxLayout(left_panel)
        lp_v.setContentsMargins(0, 0, 0, 0)
        lp_v.setSpacing(8)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setStyleSheet("QFrame#card { padding: 6px; }")
        left_card.setMinimumWidth(0)
        lv = QVBoxLayout(left_card)
        lv.setSpacing(8)
        lv.setContentsMargins(6, 8, 6, 8)

        # ---- Generation Mode Switcher ----
        mode_frame = QFrame()
        mode_frame.setObjectName("modeSwitcher")
        mode_hbox = QHBoxLayout(mode_frame)
        mode_hbox.setContentsMargins(6, 4, 6, 4)
        mode_hbox.setSpacing(8)

        self._mode_moving_btn = QPushButton("🎬 Moving")
        self._mode_moving_btn.setObjectName("modeBtn")
        self._mode_moving_btn.setToolTip("Moving Stickman generation engine")
        self._mode_moving_btn.setCheckable(True)
        self._mode_moving_btn.setChecked(True)
        self._mode_moving_btn.setProperty("data-cis", "false")

        self._mode_cis_btn = QPushButton("✦ Illustrated (CIS)")
        self._mode_cis_btn.setObjectName("modeBtn")
        self._mode_cis_btn.setToolTip("Cinematic Illustrated Stickman mode")
        self._mode_cis_btn.setCheckable(True)
        self._mode_cis_btn.setProperty("data-cis", "true")

        self._gen_mode_btn_group = QButtonGroup(self)
        self._gen_mode_btn_group.setExclusive(True)
        self._gen_mode_btn_group.addButton(self._mode_moving_btn)
        self._gen_mode_btn_group.addButton(self._mode_cis_btn)

        mode_hbox.addWidget(self._mode_moving_btn, stretch=1)
        mode_hbox.addWidget(self._mode_cis_btn, stretch=1)
        lv.addWidget(mode_frame)

        # CIS panel (shown only when CIS mode active)
        self._cis_mode_panel = CISModePanel()
        self._cis_mode_panel.hide()
        lv.addWidget(self._cis_mode_panel)

        # 1. Topic
        lv.addWidget(self._make_section_header("💡 Step 1: Topic & Hook", color="#38BDF8"))
        self._topic_edit = QLineEdit()
        self._topic_edit.setPlaceholderText("e.g., Why giving with control changes people…")
        lv.addWidget(self._topic_edit)

        # 2. Script
        lv.addWidget(self._make_section_header("📝 Step 2: Narration Script", color="#A78BFA"))

        # Script mode selector & action buttons (split cleanly across 2 rows so narrow panels never clip)
        _mode_row = QHBoxLayout()
        _mode_row.setSpacing(8)
        self._mode_as_is = QRadioButton("Use my script")
        self._mode_improve = QRadioButton("Improve")
        self._mode_auto = QRadioButton("Auto-generate")
        self._mode_as_is.setChecked(True)
        _compat_group = QButtonGroup(self)
        _compat_group.addButton(self._mode_as_is)
        _compat_group.addButton(self._mode_improve)
        _compat_group.addButton(self._mode_auto)
        for _rb in (self._mode_as_is, self._mode_improve, self._mode_auto):
            _rb.setStyleSheet(
                "QRadioButton { color: #94A3B8; font-size: 11px; spacing: 4px; }"
                "QRadioButton:checked { color: #A78BFA; }"
            )
        _mode_row.addWidget(self._mode_as_is)
        _mode_row.addWidget(self._mode_improve)
        _mode_row.addWidget(self._mode_auto)
        _mode_row.addStretch()
        lv.addLayout(_mode_row)

        _script_btns_row = QHBoxLayout()
        _script_btns_row.setSpacing(8)
        self._btn_gen_script = QPushButton("✨ Auto-Generate")
        self._btn_gen_script.setObjectName("secondary")
        self._btn_gen_script.setToolTip("Generate a fresh unique script for this topic right now")
        self._btn_gen_script.setFixedHeight(28)
        self._btn_gen_script.setStyleSheet(
            "QPushButton { background: #1E1B4B; border: 1px solid #7C3AED; color: #DDD6FE; "
            "border-radius: 6px; padding: 4px 6px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #2E1065; color: #FFFFFF; border-color: #A78BFA; }"
            "QPushButton:disabled { background: #0E131F; border-color: #243044; color: #475569; }"
        )
        self._btn_gen_script.clicked.connect(self._on_generate_script_clicked)

        self._btn_improve_script = QPushButton("⚡ Improve")
        self._btn_improve_script.setObjectName("secondary")
        self._btn_improve_script.setToolTip("Polish and enhance the script in the editor right now")
        self._btn_improve_script.setFixedHeight(28)
        self._btn_improve_script.setStyleSheet(
            "QPushButton { background: #082F49; border: 1px solid #0284C7; color: #BAE6FD; "
            "border-radius: 6px; padding: 4px 6px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: #0C4A6E; color: #FFFFFF; border-color: #38BDF8; }"
            "QPushButton:disabled { background: #0E131F; border-color: #243044; color: #475569; }"
        )
        self._btn_improve_script.clicked.connect(self._on_improve_script_clicked)

        _script_btns_row.addWidget(self._btn_gen_script, stretch=1)
        _script_btns_row.addWidget(self._btn_improve_script, stretch=1)
        lv.addLayout(_script_btns_row)

        self._mode_auto.clicked.connect(self._on_generate_script_clicked)
        self._mode_improve.clicked.connect(self._on_improve_script_clicked)

        self._script_edit = DualVoiceScriptEditor(name1="Alex", name2="Maya")
        self._script_edit.setMinimumWidth(0)
        self._script_edit.setMinimumHeight(170)
        self._script_edit.setPlaceholderText(
            "Paste or write your video narration script here…"
        )
        lv.addWidget(self._script_edit)

        self._script_meter_lbl = QLabel("0 words  •  ~0s spoken")
        self._script_meter_lbl.setStyleSheet(
            "color: #94A3B8; font-size: 11px; background: #0D1424; "
            "border: 1px solid #1E2B45; border-radius: 8px; padding: 4px 10px;"
        )
        lv.addWidget(self._script_meter_lbl)

        # Script length warning + Shorten offer
        warn_row = QHBoxLayout()
        self._script_warn_lbl = QLabel("")
        self._script_warn_lbl.setWordWrap(True)
        self._script_warn_lbl.setStyleSheet(
            "color: #F59E0B; font-size: 11px; background: #1C1A0A; "
            "border: 1px solid #78350F; border-radius: 6px; padding: 6px; "
        )
        self._script_warn_lbl.hide()
        warn_row.addWidget(self._script_warn_lbl, stretch=1)
        self._shorten_btn = QPushButton("✂ Shorten")
        self._shorten_btn.setStyleSheet(
            "background: #78350F; color: #FDE68A; border: 1px solid #92400E; "
            "padding: 6px 12px; font-size: 11px; border-radius: 6px;"
        )
        self._shorten_btn.hide()
        warn_row.addWidget(self._shorten_btn)
        lv.addLayout(warn_row)

        # 3. Duration & Format
        lv.addWidget(self._make_section_header("⏱️ Step 3: Duration & Output Format", color="#FB7185"))

        dur_grid = QGridLayout()
        dur_grid.setSpacing(8)
        dur_lbl = QLabel("Duration:")
        dur_lbl.setStyleSheet("color: #8B949E; font-size: 12px; background: transparent;")
        dur_grid.addWidget(dur_lbl, 0, 0)
        self._duration_combo = QComboBox()
        self._duration_combo.addItem("15 seconds", 15)
        self._duration_combo.addItem("30 seconds", 30)
        self._duration_combo.addItem("45 seconds", 45)
        self._duration_combo.addItem("60 seconds", 60)
        self._duration_combo.addItem("90 seconds", 90)
        self._duration_combo.addItem("Custom…", -1)
        self._duration_combo.setCurrentIndex(1)  # 30s default
        dur_grid.addWidget(self._duration_combo, 0, 1)

        self._custom_dur_spin = QSpinBox()
        self._custom_dur_spin.setRange(5, 300)
        self._custom_dur_spin.setValue(30)
        self._custom_dur_spin.setSuffix(" s")
        self._custom_dur_spin.hide()
        dur_grid.addWidget(self._custom_dur_spin, 0, 2)

        fmt_lbl = QLabel("Format:")
        fmt_lbl.setStyleSheet("color: #8B949E; font-size: 12px; background: transparent;")
        dur_grid.addWidget(fmt_lbl, 1, 0)
        self._format_combo = QComboBox()
        self._format_combo.addItem("9:16  (Instagram Reels / Shorts)", "9:16")
        self._format_combo.addItem("16:9  (Landscape YouTube)", "16:9")
        self._format_combo.addItem("1:1   (Square)", "1:1")
        dur_grid.addWidget(self._format_combo, 1, 1, 1, 2)

        exp_lbl = QLabel("Export:")
        exp_lbl.setStyleSheet("color: #8B949E; font-size: 12px; background: transparent;")
        dur_grid.addWidget(exp_lbl, 2, 0)
        self._res_combo = QComboBox()
        self._res_combo.addItem("1080p (Full HD)", "1080")
        self._res_combo.addItem("720p  (Lightweight)", "720")
        dur_grid.addWidget(self._res_combo, 2, 1)

        self._fps_combo = QComboBox()
        self._fps_combo.addItem("24 FPS", 24)
        self._fps_combo.addItem("30 FPS", 30)
        dur_grid.addWidget(self._fps_combo, 2, 2)

        bg_ai_lbl = QLabel("Background AI:")
        bg_ai_lbl.setStyleSheet("color: #8B949E; font-size: 12px; background: transparent;")
        dur_grid.addWidget(bg_ai_lbl, 3, 0)
        self._bg_engine_combo = QComboBox()
        self._bg_engine_combo.addItem("🎨 Procedural Vector AI (Instant • 0% CPU)", "procedural")
        self._bg_engine_combo.addItem("✨ LCM DreamShaper AI (Cinematic Diffusion)", "lcm")
        for _cb in (self._duration_combo, self._format_combo, self._res_combo, self._fps_combo, self._bg_engine_combo):
            _cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            _cb.setMinimumContentsLength(5)
        dur_grid.addWidget(self._bg_engine_combo, 3, 1, 1, 2)
        lv.addLayout(dur_grid)

        lv.addStretch()

        left_scroll.setWidget(left_card)
        lp_v.addWidget(left_scroll, stretch=1)

        # Sticky Footer CTA Bar (always visible without scrolling!)
        sticky_footer = QFrame()
        sticky_footer.setObjectName("card")
        sf_v = QVBoxLayout(sticky_footer)
        sf_v.setContentsMargins(10, 8, 10, 10)
        sf_v.setSpacing(6)

        row_tools = QHBoxLayout()
        row_tools.setSpacing(6)
        _foot_sec_qss = (
            "QPushButton { background: #0E1A2B; border: 1px solid #0284C7; color: #38BDF8; "
            "font-weight: 600; font-size: 12px; padding: 8px 6px; border-radius: 9px; }"
            "QPushButton:hover { background: #12253E; border-color: #38BDF8; color: #FFFFFF; }"
            "QPushButton:disabled { background: #101622; color: #475569; border-color: #1A2434; }"
        )
        self._preview_render_btn = QPushButton("⚡ Fast Preview")
        self._preview_render_btn.setObjectName("secondary")
        self._preview_render_btn.setStyleSheet(_foot_sec_qss)
        self._preview_render_btn.setToolTip("Render fast low-res preview MP4")
        row_tools.addWidget(self._preview_render_btn, stretch=1)

        self._storyboard_btn = QPushButton("🎞 Storyboard")
        self._storyboard_btn.setObjectName("secondary")
        self._storyboard_btn.setStyleSheet(_foot_sec_qss)
        self._storyboard_btn.setToolTip("Inspect and edit scenes before encoding (Ctrl+Shift+S)")
        self._storyboard_btn.clicked.connect(self._open_storyboard_editor)
        row_tools.addWidget(self._storyboard_btn, stretch=1)

        self._queue_btn = QPushButton("➕ Queue")
        self._queue_btn.setStyleSheet("QPushButton { padding: 8px 8px; font-size: 12px; }")
        self._queue_btn.setToolTip("Add current project to Batch Queue (Ctrl+B)")
        self._queue_btn.clicked.connect(lambda: (self._batch_panel.add_current_project(), self._tabs.setCurrentIndex(4)))
        row_tools.addWidget(self._queue_btn)
        sf_v.addLayout(row_tools)

        self._generate_btn = QPushButton("🎬  Generate Video")
        self._generate_btn.setObjectName("primary")
        sf_v.addWidget(self._generate_btn)

        lp_v.addWidget(sticky_footer)
        splitter.addWidget(left_panel)

        # ---- Right Panel (Tabs) ----
        self._tabs = QTabWidget()

        # Tab 1: Mode-aware Style View (Mode 1 cards vs Mode 2 CIS summary banner)
        self._style_stack = QStackedWidget()
        self._style_selector = StyleSelector()
        self._style_stack.addWidget(self._style_selector)

        cis_info_page = QWidget()
        cis_v = QVBoxLayout(cis_info_page)
        cis_v.setAlignment(Qt.AlignCenter)
        cis_v.setSpacing(14)
        cis_card = QFrame()
        cis_card.setObjectName("card")
        cis_card.setMaximumWidth(560)
        cc_v = QVBoxLayout(cis_card)
        cc_v.setContentsMargins(24, 24, 24, 24)
        cc_v.setSpacing(10)
        c_title = QLabel("✦ Cinematic Illustrated Stickman Mode Active")
        c_title.setStyleSheet("color: #FB7185; font-size: 17px; font-weight: 800; background: transparent;")
        cc_v.addWidget(c_title)
        c_body = QLabel(
            "In Mode 2 (Cinematic Illustrated), visual theme (Sketchbook Ink / Warm Editorial / Obsidian Neon), "
            "multi-domain choreography, scene density, and local diffusion/vector rendering are configured directly inside "
            "the Cinematic Illustrated panel on the left."
        )
        c_body.setWordWrap(True)
        c_body.setStyleSheet("color: #CBD5E1; font-size: 13px; background: transparent;")
        cc_v.addWidget(c_body)
        back_m1_btn = QPushButton("🎬 Switch back to Moving Stickman Styles (S1–S15)")
        back_m1_btn.clicked.connect(lambda: self._mode_moving_btn.click())
        cc_v.addWidget(back_m1_btn)
        cis_v.addWidget(cis_card)
        self._style_stack.addWidget(cis_info_page)

        self._tabs.addTab(self._style_stack, "🎨  Animation Style")

        # Tab 2: Voice selection (escape & -> && for Qt mnemonic prevention)
        self._voice_panel = VoicePanel()
        self._tabs.addTab(self._voice_panel, "🎙️  Voice && Speech")

        # Tab 3: Audio & Captions
        self._tabs.addTab(self._build_audio_captions_tab(), "🎵  Audio && Captions")

        # Tab 4: Preview & Export
        preview_tab = QWidget()
        pt_v = QVBoxLayout(preview_tab)
        pt_v.setContentsMargins(6, 6, 6, 6)
        self._preview_player = PreviewPlayer(ffmpeg_path=getattr(self.pipeline, "ffmpeg_path", None))
        pt_v.addWidget(self._preview_player, stretch=1)

        regen_row = QHBoxLayout()
        self._output_path_lbl = QLabel("Ready — click Generate Video to create an MP4.")
        self._output_path_lbl.setStyleSheet(
            "color: #8B949E; font-size: 11px; background: transparent;"
        )
        regen_row.addWidget(self._output_path_lbl, stretch=1)
        self._regen_btn = QPushButton("🔄  Regenerate")
        self._regen_btn.setEnabled(False)
        regen_row.addWidget(self._regen_btn)
        pt_v.addLayout(regen_row)
        self._tabs.addTab(preview_tab, "▶  Preview && Export")

        # Tab 5: Offline Batch Queue
        from engine.cis_pipeline import CISPipeline
        self._batch_panel = BatchQueuePanel(
            queue_path=self.config.get_batch_queue_path(),
            pipeline_factory=lambda is_cis: (
                CISPipeline(
                    llm_manager=self.llm,
                    tts_manager=self.tts,
                    output_dir=self.config.get_output_dir(),
                    temp_dir=self.config.get_temp_dir(),
                )
                if is_cis
                else self.pipeline
            ),
            collect_params_fn=lambda: (
                self._cis_mode_active,
                (
                    {**self._collect_params(preview_mode=False), **self._cis_mode_panel.get_cis_settings(), "style": "cis_illustrated"}
                    if self._cis_mode_active
                    else self._collect_params(preview_mode=False)
                ),
            ),
        )
        self._tabs.addTab(self._batch_panel, "📦  Batch Queue")

        splitter.addWidget(self._tabs)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 620])
        root.addWidget(splitter, stretch=1)

        # Status Bar
        self._status_bar = QStatusBar()
        self._status_bar.setStyleSheet(
            "background: #0D1117; border-top: 1px solid #21262D; color: #8B949E; font-size: 11px;"
        )
        self.setStatusBar(self._status_bar)

    def _build_audio_captions_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setSpacing(14)

        # ---- Music & Mixing Group ----
        music_grp = QGroupBox("Background Music & Sound Mixing (100% Royalty-Free Local Audio)")
        mg = QVBoxLayout(music_grp)
        mg.setSpacing(10)

        m_row = QHBoxLayout()
        ml = QLabel("Music Style:")
        ml.setStyleSheet("color: #8B949E; font-size: 12px;")
        m_row.addWidget(ml)
        self._music_combo = QComboBox()
        self._music_combo.addItem("Auto (Match Animation Style)", "auto")
        self._music_combo.addItem("None", "none")
        self._music_combo.addItem("Calm Background", "calm")
        self._music_combo.addItem("Cozy Lo-Fi Rhodes", "lofi")
        self._music_combo.addItem("Feudal Pentatonic", "feudal")
        self._music_combo.addItem("Tribal Cave Pulse", "tribal")
        self._music_combo.addItem("Noir Jazz", "noir_jazz")
        self._music_combo.addItem("Dark Ambient", "dark_ambient")
        self._music_combo.addItem("Emotional", "emotional")
        self._music_combo.addItem("Tension", "tension")
        self._music_combo.addItem("Energetic", "energetic")
        self._music_combo.addItem("Custom MP3 / WAV File…", "custom")
        self._music_combo.setCurrentIndex(0)
        m_row.addWidget(self._music_combo, stretch=1)

        self._import_music_btn = QPushButton("📂 Import Audio")
        self._import_music_btn.hide()
        m_row.addWidget(self._import_music_btn)
        mg.addLayout(m_row)

        self._custom_music_lbl = QLabel("")
        self._custom_music_lbl.setStyleSheet(
            "color: #06B6D4; font-size: 11px; background: transparent;"
        )
        self._custom_music_lbl.hide()
        mg.addWidget(self._custom_music_lbl)

        # Sliders for voice, music, sfx, fade-in, fade-out
        self._voice_vol_slider, _ = self._add_labeled_slider(mg, "Voice Volume", 20, 150, 100, "{}%")
        self._music_vol_slider, _ = self._add_labeled_slider(mg, "Music Volume", 0, 100, 25, "{}%")
        self._sfx_vol_slider, _   = self._add_labeled_slider(mg, "Sound Effects Volume", 0, 100, 65, "{}%")
        self._fade_in_slider, _   = self._add_labeled_slider(mg, "Audio Fade-In", 0, 30, 5, lambda x: f"{x/10:.1f}s")
        self._fade_out_slider, _  = self._add_labeled_slider(mg, "Audio Fade-Out", 0, 30, 5, lambda x: f"{x/10:.1f}s")
        v.addWidget(music_grp)

        # ---- Captions Group ----
        cap_grp = QGroupBox("Captions & Subtitles (Instagram Safe Area)")
        cg = QGridLayout(cap_grp)
        cg.setSpacing(10)

        def _glbl(t: str) -> QLabel:
            l = QLabel(t)
            l.setStyleSheet("color: #8B949E; font-size: 12px;")
            return l

        cg.addWidget(_glbl("Caption Style:"), 0, 0)
        self._cap_style_combo = QComboBox()
        self._cap_style_combo.addItem("Bold Social Media", "bold_social")
        self._cap_style_combo.addItem("Word Highlight", "word_highlight")
        self._cap_style_combo.addItem("Karaoke Sweep", "karaoke")
        self._cap_style_combo.addItem("Normal Subtitles", "normal")
        self._cap_style_combo.addItem("Minimal Subtitles", "minimal")
        self._cap_style_combo.addItem("No Captions", "none")
        cg.addWidget(self._cap_style_combo, 0, 1)

        cg.addWidget(_glbl("Font:"), 1, 0)
        self._cap_font_combo = QComboBox()
        self._cap_font_combo.addItems(["Arial Bold", "Segoe UI Bold", "Verdana Bold", "Calibri Bold", "Tahoma"])
        cg.addWidget(self._cap_font_combo, 1, 1)

        cg.addWidget(_glbl("Font Size:"), 2, 0)
        self._cap_size_spin = QSpinBox()
        self._cap_size_spin.setRange(20, 72)
        self._cap_size_spin.setValue(38)
        self._cap_size_spin.setSuffix(" px")
        cg.addWidget(self._cap_size_spin, 2, 1)

        cg.addWidget(_glbl("Position:"), 3, 0)
        self._cap_pos_combo = QComboBox()
        self._cap_pos_combo.addItem("Auto (Smart Safe Position)", "auto")
        self._cap_pos_combo.addItem("Bottom (Safe Area)", "bottom")
        self._cap_pos_combo.addItem("Center", "center")
        self._cap_pos_combo.addItem("Top", "top")
        cg.addWidget(self._cap_pos_combo, 3, 1)

        cg.addWidget(_glbl("Highlight Color:"), 4, 0)
        hl_row = QHBoxLayout()
        self._cap_color_btn = QPushButton("Auto (Style Match)")
        self._cap_color_auto_btn = QPushButton("Reset Auto")
        self._cap_color_auto_btn.setFixedWidth(90)
        self._cap_color_auto_btn.clicked.connect(self._on_reset_highlight_color)
        hl_row.addWidget(self._cap_color_btn, stretch=1)
        hl_row.addWidget(self._cap_color_auto_btn)
        self._update_color_button()
        cg.addLayout(hl_row, 4, 1)

        v.addWidget(cap_grp)
        v.addStretch()
        scroll.setWidget(inner)
        return scroll

    @staticmethod
    def _add_labeled_slider(
        parent_layout: QVBoxLayout,
        title: str,
        minimum: int,
        maximum: int,
        default: int,
        fmt: Any,
    ) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        lbl = QLabel(title)
        lbl.setStyleSheet("color: #8B949E; font-size: 12px;")
        row.addWidget(lbl)
        fmt_fn = fmt if callable(fmt) else (lambda val, s=fmt: s.format(val))
        val_lbl = QLabel(fmt_fn(default))
        val_lbl.setFixedWidth(52)
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_lbl.setStyleSheet("color: #E6EDF3; font-size: 12px;")
        row.addStretch()
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(default)
        slider.valueChanged.connect(lambda val, lbl=val_lbl, fn=fmt_fn: lbl.setText(fn(val)))
        parent_layout.addWidget(slider)
        return slider, val_lbl

    # ------------------------------------------------------------------
    # Signals & Event Handlers
    # ------------------------------------------------------------------

    def _connect_signals(self) -> None:
        self._cis_mode_panel.auto_speed_changed.connect(self._voice_panel.set_auto_speed)
        self._voice_panel.auto_speed_changed.connect(self._cis_mode_panel.set_auto_speed)
        self._bg_engine_combo.currentIndexChanged.connect(self._on_bg_engine_changed)
        self._cis_mode_panel.illustration_mode_changed.connect(self._on_cis_illus_mode_changed)
        self._duration_combo.currentIndexChanged.connect(self._on_duration_changed)
        self._custom_dur_spin.valueChanged.connect(self._check_script_length)
        self._script_edit.textChanged.connect(self._script_len_timer.start)
        self._script_edit.mode_changed.connect(self._voice_panel.set_dialogue_mode)
        self._voice_panel.dialogue_mode_changed.connect(self._script_edit.set_dialogue_mode)
        self._voice_panel.speaker_names_changed.connect(self._script_edit.set_speaker_names)
        self._script_edit.preview_turn_requested.connect(self._on_preview_turn)

        self._shorten_btn.clicked.connect(self._on_shorten_script_clicked)

        self._music_combo.currentIndexChanged.connect(self._on_music_changed)
        self._import_music_btn.clicked.connect(self._on_import_music)
        self._cap_color_btn.clicked.connect(self._on_pick_highlight_color)

        # Mode switcher
        self._mode_moving_btn.clicked.connect(lambda: self._on_gen_mode_changed(False))
        self._mode_cis_btn.clicked.connect(lambda: self._on_gen_mode_changed(True))

        self._voice_panel.set_preview_callback(self._on_preview_voice)
        self._settings_btn.clicked.connect(self.show_settings)
        self._recent_combo.currentIndexChanged.connect(self._on_load_recent_project)

        self._preview_render_btn.clicked.connect(lambda: self._on_generate_clicked(preview_mode=True))
        self._generate_btn.clicked.connect(lambda: self._on_generate_clicked(preview_mode=False))
        self._regen_btn.clicked.connect(self._on_regenerate_clicked)

    def _populate_voices(self) -> None:
        voices = self.tts.get_available_voices()
        self._voice_panel.set_voices(voices)
        saved_voice = self.config.get("default_voice", "")
        if saved_voice:
            self._voice_panel.set_selected_voice(saved_voice)

    def _get_selected_duration(self) -> int:
        val = self._duration_combo.currentData()
        if val == -1:
            return self._custom_dur_spin.value()
        return int(val or 30)

    def _on_gen_mode_changed(self, cis_active: bool) -> None:
        """Toggle between Moving Stickman and CIS generation modes."""
        self._cis_mode_active = cis_active
        self._cis_mode_panel.setVisible(cis_active)
        if hasattr(self, "_style_stack"):
            self._style_stack.setCurrentIndex(1 if cis_active else 0)
        if cis_active:
            self._generate_btn.setText("✦  Generate Illustrated Video")
            self._status_bar.showMessage(
                "✦ Cinematic Illustrated mode — multi-sprite choreography with native Python & FFmpeg rendering"
            )
        else:
            self._generate_btn.setText("🎬  Generate Video")
            self._check_ai_status()

    def _on_bg_engine_changed(self) -> None:
        bg_val = self._bg_engine_combo.currentData() or "procedural"
        self._cis_mode_panel.set_illustration_mode("lcm" if bg_val == "lcm" else "pil")

    def _on_cis_illus_mode_changed(self, mode: str) -> None:
        target = "lcm" if str(mode or "").lower() == "lcm" else "procedural"
        self._bg_engine_combo.blockSignals(True)
        for i in range(self._bg_engine_combo.count()):
            if self._bg_engine_combo.itemData(i) == target:
                self._bg_engine_combo.setCurrentIndex(i)
                break
        self._bg_engine_combo.blockSignals(False)

    def _on_duration_changed(self) -> None:
        is_custom = self._duration_combo.currentData() == -1
        self._custom_dur_spin.setVisible(is_custom)
        self._check_script_length()

    def _check_script_length(self) -> None:
        text = self._script_edit.toPlainText().strip()
        target = self._get_selected_duration()
        speed = self._voice_panel.get_voice_settings().get("speed", 1.0)

        # Dual-Voice dialogue stats
        if hasattr(self._script_edit, "get_stats"):
            stats = self._script_edit.get_stats(speed=speed)
            if stats.get("dialogue_mode"):
                n1 = stats.get("name1", "Alex")
                n2 = stats.get("name2", "Maya")
                s1_w = stats.get("s1_words", 0)
                s2_w = stats.get("s2_words", 0)
                tot_w = stats.get("total_words", 0)
                tot_sec = stats.get("total_sec", 0.0)
                if not text or tot_w == 0:
                    self._script_meter_lbl.setText(f"👤 {n1} + 👥 {n2}  •  0 words  •  Target: ~{int(target * 2.4)} words ({target}s)")
                    self._script_meter_lbl.setStyleSheet("color: #8B949E; font-size: 11px; background: #0D1424; border: 1px solid #1E2B45; border-radius: 8px; padding: 4px 10px;")
                    self._script_warn_lbl.hide()
                    self._shorten_btn.hide()
                    return
                if tot_sec > target * 1.25:
                    self._script_meter_lbl.setText(f"👤 {n1}: {s1_w}w  •  👥 {n2}: {s2_w}w  •  Total: {tot_w}w (~{tot_sec:.0f}s - Long for {target}s)")
                    self._script_meter_lbl.setStyleSheet("color: #F59E0B; font-size: 11px; background: #1C170A; border: 1px solid #78350F; border-radius: 8px; padding: 4px 10px;")
                    self._script_warn_lbl.setText(f"⚠ Dialogue is {tot_w} words (~{tot_sec:.0f}s) for a {target}s video.")
                    self._script_warn_lbl.show()
                    self._shorten_btn.show()
                elif tot_sec < target * 0.55 and target >= 15:
                    self._script_meter_lbl.setText(f"👤 {n1}: {s1_w}w  •  👥 {n2}: {s2_w}w  •  Total: {tot_w}w (~{tot_sec:.0f}s - Short for {target}s)")
                    self._script_meter_lbl.setStyleSheet("color: #38BDF8; font-size: 11px; background: #081B2B; border: 1px solid #0369A1; border-radius: 8px; padding: 4px 10px;")
                    self._script_warn_lbl.hide()
                    self._shorten_btn.hide()
                else:
                    self._script_meter_lbl.setText(f"👤 {n1}: {s1_w}w  •  👥 {n2}: {s2_w}w  •  Total: {tot_w}w (~{tot_sec:.0f}s  ✓ Balanced)")
                    self._script_meter_lbl.setStyleSheet("color: #22C55E; font-size: 11px; background: #092014; border: 1px solid #15803D; border-radius: 8px; padding: 4px 10px;")
                    self._script_warn_lbl.hide()
                    self._shorten_btn.hide()
                return

        # Solo narration stats
        if not text:
            self._script_meter_lbl.setText(f"0 words  •  Target: ~{int(target * 2.4)} words ({target}s)")
            self._script_meter_lbl.setStyleSheet("color: #8B949E; font-size: 11px; background: #0D1424; border: 1px solid #1E2B45; border-radius: 8px; padding: 4px 10px;")
            self._script_warn_lbl.hide()
            self._shorten_btn.hide()
            return
        words = len(text.split())
        est_sec = words / (2.4 * max(0.5, speed))

        if est_sec > target * 1.25:
            self._script_meter_lbl.setText(f"{words} words  •  ~{est_sec:.0f}s spoken (Long for {target}s)")
            self._script_meter_lbl.setStyleSheet("color: #F59E0B; font-size: 11px; background: #1C170A; border: 1px solid #78350F; border-radius: 8px; padding: 4px 10px;")
            self._script_warn_lbl.setText(
                f"⚠ Script is {words} words (~{est_sec:.0f}s) for a {target}s video. Offer to shorten?"
            )
            self._script_warn_lbl.show()
            self._shorten_btn.show()
        elif est_sec < target * 0.55 and target >= 15:
            self._script_meter_lbl.setText(f"{words} words  •  ~{est_sec:.0f}s spoken (Short for {target}s — click Improve to expand)")
            self._script_meter_lbl.setStyleSheet("color: #38BDF8; font-size: 11px; background: #081B2B; border: 1px solid #0369A1; border-radius: 8px; padding: 4px 10px;")
            self._script_warn_lbl.hide()
            self._shorten_btn.hide()
        else:
            self._script_meter_lbl.setText(f"{words} words  •  ~{est_sec:.0f}s spoken  ✓ Fits {target}s cleanly")
            self._script_meter_lbl.setStyleSheet("color: #22C55E; font-size: 11px; background: #092014; border: 1px solid #15803D; border-radius: 8px; padding: 4px 10px;")
            self._script_warn_lbl.hide()
            self._shorten_btn.hide()

    def _on_music_changed(self) -> None:
        is_custom = self._music_combo.currentData() == "custom"
        self._import_music_btn.setVisible(is_custom)
        self._custom_music_lbl.setVisible(is_custom and bool(self._custom_music_path))

    def _on_import_music(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Background Music",
            "",
            "Audio Files (*.mp3 *.wav *.ogg *.m4a);;All Files (*)",
        )
        if path:
            self._custom_music_path = path
            self._custom_music_lbl.setText(f"Selected: {os.path.basename(path)}")
            self._custom_music_lbl.show()

    def _on_pick_highlight_color(self) -> None:
        initial = QColor(self._highlight_color or "#FFD700")
        col = QColorDialog.getColor(initial, self, "Select Highlight Color")
        if col.isValid():
            self._highlight_color = col.name().upper()
            self._update_color_button()

    def _on_reset_highlight_color(self) -> None:
        self._highlight_color = ""
        self._update_color_button()

    def _update_color_button(self) -> None:
        if not self._highlight_color:
            self._cap_color_btn.setText("🎨  Auto (Style Match)")
            self._cap_color_btn.setStyleSheet(
                "background: #21262D; color: #06B6D4; font-weight: bold; "
                "border: 1px solid #30363D; border-radius: 8px;"
            )
        else:
            self._cap_color_btn.setText(f"■  {self._highlight_color}")
            self._cap_color_btn.setStyleSheet(
                f"background: #21262D; color: {self._highlight_color}; font-weight: bold; "
                "border: 1px solid #30363D; border-radius: 8px;"
            )

    def _on_preview_voice(self, voice_id: str, preview_text: str) -> None:
        if self._preview_worker is not None and self._preview_worker.isRunning():
            return
        vs = self._voice_panel.get_voice_settings()
        spd = vs.get("speed", 1.0)
        pit = vs.get("pitch", 0.0)
        self._status_bar.showMessage("🎙 Synthesizing voice preview…")
        self._preview_worker = ScriptWorkerThread(
            lambda: self.tts.preview_voice(voice_id=voice_id, text=preview_text, speed=spd, pitch=pit) or ""
        )
        self._preview_worker.finished_text.connect(lambda wav: self._on_preview_audio_ready(wav, "voice"))
        self._preview_worker.start()

    def _on_preview_turn(self, speaker_idx: int, text: str) -> None:
        if self._preview_worker is not None and self._preview_worker.isRunning():
            return
        cfg = self._voice_panel.get_speaker_voice_settings(speaker_idx)
        vid, spd, pit = cfg["voice_id"], cfg["speed"], cfg["pitch"]
        spk_name = cfg.get("name", "Speaker")
        self._status_bar.showMessage(f"🎙 Synthesizing preview for {spk_name}…")
        self._preview_worker = ScriptWorkerThread(
            lambda: self.tts.preview_voice(voice_id=vid, text=text, speed=spd, pitch=pit) or ""
        )
        self._preview_worker.finished_text.connect(lambda wav: self._on_preview_audio_ready(wav, spk_name))
        self._preview_worker.start()

    def _on_preview_audio_ready(self, wav_path: str, label: str) -> None:
        if wav_path and os.path.exists(wav_path):
            self._status_bar.showMessage(f"▶ Playing preview ({label})")
            try:
                import winsound
                winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            except Exception as exc:
                logger.warning("Could not play preview audio: %s", exc)
        else:
            QMessageBox.warning(self, "Preview Failed", f"Could not synthesize voice preview for {label}.")

    # ------------------------------------------------------------------
    # Script AI Helpers
    # ------------------------------------------------------------------

    def _script_busy(self) -> bool:
        return self._script_thread is not None and self._script_thread.isRunning()

    def _on_generate_script_clicked(self) -> None:
        if self._script_busy():
            return
        topic = self._topic_edit.text().strip()
        if not topic:
            QMessageBox.information(self, "Enter Topic", "Please enter a video topic first.")
            return
        dur = self._get_selected_duration()
        style = self._style_selector.get_selected_style()
        vs = self._voice_panel.get_voice_settings()
        is_dial = (
            self._script_edit.is_dialogue_mode()
            if hasattr(self._script_edit, "is_dialogue_mode")
            else bool(vs.get("dialogue_mode", False))
        )
        s1 = vs.get("speaker1", {})
        s2 = vs.get("speaker2", {})
        addr = bool(vs.get("address_by_name", True))

        if hasattr(self, "_btn_gen_script"):
            self._btn_gen_script.setEnabled(False)
            self._btn_gen_script.setText("✨ Generating…")

        import time as _t, random as _r
        gen_seed = (int(_t.time() * 1000) ^ _r.randint(1, 999999)) & 0x7FFFFFFF

        self._script_thread = ScriptWorkerThread(
            lambda: self.planner.generate_script(
                topic=topic,
                duration=dur,
                style=style,
                dialogue_mode=is_dial,
                name1=s1.get("name", "Alex"),
                name2=s2.get("name", "Maya"),
                address_by_name=addr,
                seed=gen_seed,
            )
        )
        self._script_thread.finished_text.connect(self._on_script_ready_gen)
        self._script_thread.start()

    def _on_script_ready_gen(self, text: str) -> None:
        if hasattr(self, "_btn_gen_script"):
            self._btn_gen_script.setEnabled(True)
            self._btn_gen_script.setText("✨ Auto-Generate")
        if text:
            self._script_edit.setPlainText(text)
            self._mode_as_is.setChecked(True)

    def _on_improve_script_clicked(self) -> None:
        if self._script_busy():
            return
        script = self._script_edit.toPlainText().strip()
        if not script:
            QMessageBox.information(self, "No Script", "Paste a script first or generate one from topic.")
            return
        topic = self._topic_edit.text().strip()
        dur = self._get_selected_duration()
        style = self._style_selector.get_selected_style()
        vs = self._voice_panel.get_voice_settings()
        is_dial = (
            self._script_edit.is_dialogue_mode()
            if hasattr(self._script_edit, "is_dialogue_mode")
            else bool(vs.get("dialogue_mode", False))
        )
        s1 = vs.get("speaker1", {})
        s2 = vs.get("speaker2", {})
        addr = bool(vs.get("address_by_name", True))

        if hasattr(self, "_btn_improve_script"):
            self._btn_improve_script.setEnabled(False)
            self._btn_improve_script.setText("⚡ Improving…")

        self._script_thread = ScriptWorkerThread(
            lambda: self.planner.improve_script(
                script=script,
                topic=topic,
                style=style,
                duration=dur,
                dialogue_mode=is_dial,
                name1=s1.get("name", "Alex"),
                name2=s2.get("name", "Maya"),
                address_by_name=addr,
            )
        )
        self._script_thread.finished_text.connect(self._on_script_ready_imp)
        self._script_thread.start()

    def _on_script_ready_imp(self, text: str) -> None:
        if hasattr(self, "_btn_improve_script"):
            self._btn_improve_script.setEnabled(True)
            self._btn_improve_script.setText("⚡ Improve")
        if text:
            self._script_edit.setPlainText(text)

    def _on_shorten_script_clicked(self) -> None:
        if self._script_busy():
            return
        script = self._script_edit.toPlainText().strip()
        if not script:
            return
        topic = self._topic_edit.text().strip()
        dur = self._get_selected_duration()
        style = self._style_selector.get_selected_style()
        self._shorten_btn.setEnabled(False)
        self._script_thread = ScriptWorkerThread(
            lambda: self.planner.shorten_script(script=script, target_duration=dur, topic=topic, style=style)
        )
        self._script_thread.finished_text.connect(self._on_script_shortened)
        self._script_thread.start()

    def _on_script_shortened(self, text: str) -> None:
        self._shorten_btn.setEnabled(True)
        if text:
            self._script_edit.setPlainText(text)

    # ------------------------------------------------------------------
    # Video Generation
    # ------------------------------------------------------------------

    def _validate_inputs(self) -> tuple[bool, str]:
        topic = self._topic_edit.text().strip()
        script = self._script_edit.toPlainText().strip()
        if not topic and not script:
            return False, "Please enter a topic or paste a script."
        if not script and not self._mode_auto.isChecked():
            return False, "Please paste a script or choose 'Auto-generate' mode."
        if self._music_combo.currentData() == "custom" and not self._custom_music_path:
            return False, "You selected Custom music — please import an MP3/WAV file or choose another music style."
        return True, ""

    def _collect_params(self, preview_mode: bool = False) -> dict:
        vs = self._voice_panel.get_voice_settings()
        script_txt = self._script_edit.toPlainText().strip()
        is_dial = (
            self._script_edit.is_dialogue_mode()
            if hasattr(self._script_edit, "is_dialogue_mode")
            else bool(vs.get("dialogue_mode", False))
        )
        if not is_dial and script_txt:
            from tts.tts_manager import TTSManager
            n1 = str((vs.get("speaker1") or {}).get("name", "Alex"))
            n2 = str((vs.get("speaker2") or {}).get("name", "Maya"))
            detected_turns = TTSManager.parse_dialogue_script(script_txt, name1=n1, name2=n2) if hasattr(TTSManager, "parse_dialogue_script") else []
            if len(detected_turns) >= 2:
                is_dial = True
        if self._mode_auto.isChecked():
            script_mode = "auto_generate"
        elif self._mode_improve.isChecked():
            script_mode = "improve"
        else:
            script_mode = "use_as_is"

        voice_vol = (self._voice_vol_slider.value() / 100.0) * (vs.get("volume", 100) / 100.0)
        sel_style = self._style_selector.get_selected_style()
        sel_variant = self._style_selector.get_selected_variant()
        pack, _ = resolve_style_pack(sel_style, sel_variant or None)
        raw_music = self._music_combo.currentData() or "auto"
        eff_music = pack.preferred_music if raw_music == "auto" else raw_music

        return {
            "topic": self._topic_edit.text().strip() or "Stickman Story",
            "script": self._script_edit.toPlainText().strip(),
            "script_mode": script_mode,
            "duration": self._get_selected_duration(),
            "style": sel_style,
            "style_variant": sel_variant,
            "voice_id": vs.get("voice_id", ""),
            "voice_speed": vs.get("speed", 1.0),
            "auto_voice_speed": bool(vs.get("auto_speed", False)),
            "voice_pitch": vs.get("pitch", 0.0),
            "dialogue_mode": is_dial,
            "speaker1": vs.get("speaker1", {}),
            "speaker2": vs.get("speaker2", {}),
            "address_by_name": bool(vs.get("address_by_name", True)),
            "acoustic_mastering": bool(vs.get("acoustic_mastering", True)),
            "format": self._format_combo.currentData() or "9:16",
            "resolution": self._res_combo.currentData() or "1080",
            "fps": int(self._fps_combo.currentData() or 24),
            "use_lcm": self._bg_engine_combo.currentData() == "lcm",
            "preview_mode": preview_mode,
            "use_hardware_encoding": bool(self.config.get("use_hardware_encoding", True)),
            "unload_llm": bool(self.config.get("unload_llm_after_planning", True)),
            "music_style": eff_music,
            "custom_music_path": self._custom_music_path,
            "voice_volume": voice_vol,
            "music_volume": self._music_vol_slider.value() / 100.0,
            "sfx_volume": self._sfx_vol_slider.value() / 100.0,
            "fade_in": self._fade_in_slider.value() / 10.0,
            "fade_out": self._fade_out_slider.value() / 10.0,
            "caption_style": self._cap_style_combo.currentData() or "bold_social",
            "caption_font_name": self._cap_font_combo.currentText(),
            "caption_font_size": self._cap_size_spin.value(),
            "caption_position": self._cap_pos_combo.currentData() or "auto",
            "caption_highlight_color": self._highlight_color,
            "llm_temperature": float(self.config.get("llm_temperature", 0.7)),
            **{k: self.config.get(k, default) for k, default in (
                ("auto_repair", True), ("scene_memory", False), ("global_memory", False),
                ("resource_profile", "balanced"), ("generation_seed", 17), ("visual_diversity", .75),
                ("creativity_level", .65), ("animation_intensity", 1.0), ("visual_complexity", "balanced"))},
            "pronunciation_glossary": self.config.get("pronunciation_glossary", {}),
            "max_render_ram_gb": int(self.config.get("max_render_ram_gb", 3)),
            "frame_batch_size": int(self.config.get("frame_batch_size", 48)),
            "enable_editor_badge": bool(self.config.get("enable_editor_badge", False)),
            "auto_export_srt": bool(self.config.get("auto_export_srt", True)),
            "brand_handle": str(self.config.get("brand_handle", "")),
            "brand_watermark_enabled": bool(self.config.get("brand_watermark_enabled", False)),
            "brand_watermark_opacity": float(self.config.get("brand_watermark_opacity", 0.65)),
            "brand_primary_color": str(self.config.get("brand_primary_color", "#7C3AED")),
            "brand_accent_color": str(self.config.get("brand_accent_color", "#F59E0B")),
        }

    def _on_generate_clicked(self, preview_mode: bool = False) -> None:
        valid, err = self._validate_inputs()
        if not valid:
            QMessageBox.warning(self, "Missing Input", err)
            return

        # Warn cleanly if script is significantly longer than chosen duration
        if not preview_mode and self._script_warn_lbl.isVisible():
            resp = QMessageBox.question(
                self,
                "Script Longer Than Duration",
                self._script_warn_lbl.text() + "\n\nClick Yes to shorten automatically first, or No to keep full script and adjust pacing.",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            )
            if resp == QMessageBox.Cancel:
                return
            if resp == QMessageBox.Yes:
                raw_script = self._script_edit.toPlainText().strip()
                dur = self._get_selected_duration()
                top = self._topic_edit.text().strip()
                sty = self._style_selector.get_selected_style()
                self._generate_btn.setEnabled(False)
                self._preview_render_btn.setEnabled(False)
                self._status_bar.showMessage("✂ Condensing script before rendering…")
                self._script_thread = ScriptWorkerThread(
                    lambda: self.planner.shorten_script(raw_script, dur, topic=top, style=sty)
                )
                self._script_thread.finished_text.connect(
                    lambda txt: self._finish_shorten_then_generate(txt, preview_mode)
                )
                self._script_thread.start()
                return

        self._launch_generation(preview_mode)

    def _finish_shorten_then_generate(self, shortened: str, preview_mode: bool) -> None:
        self._generate_btn.setEnabled(True)
        self._preview_render_btn.setEnabled(True)
        if shortened:
            self._script_edit.setPlainText(shortened)
        self._launch_generation(preview_mode)

    def _launch_generation(self, preview_mode: bool, preplanned_scenes: Optional[list[dict]] = None) -> None:
        params = self._collect_params(preview_mode=preview_mode)
        if preplanned_scenes:
            params["preplanned_scenes"] = preplanned_scenes
        self._last_params = params
        self._save_settings()
        if self._cis_mode_active:
            self._start_cis_generation(params)
        else:
            self._start_generation(params)

    def _open_creator_tools(self) -> None:
        from ui.creator_tools_dialog import CreatorToolsDialog
        if hasattr(self.tts, "set_pronunciation_map"):
            self.tts.set_pronunciation_map(self.config.get("pronunciation_glossary", {}))
        dlg = CreatorToolsDialog(
            topic=self._topic_edit.text().strip(),
            script=self._script_edit.toPlainText().strip(),
            scenes=self._edited_scenes,
            style_id=self._style_selector.get_selected_style(),
            style_variant=self._style_selector.get_selected_variant() or None,
            brand_handle=str(self.config.get("brand_handle", "")),
            output_dir=self.config.get_output_dir(),
            pronunciation_map=self.config.get("pronunciation_glossary", {}),
            parent=self,
        )
        if dlg.exec():
            new_pron = dlg.get_pronunciation_map()
            self.config.set("pronunciation_glossary", new_pron, save=True)
            if hasattr(self.tts, "set_pronunciation_map"):
                self.tts.set_pronunciation_map(new_pron)
            short_sc = dlg.get_extracted_short_scenes()
            if short_sc:
                self._edited_scenes = short_sc
                self._status_bar.showMessage(f"✂ Loaded {len(short_sc)} extracted highlight scenes.")

    def _open_brand_kit(self) -> None:
        dlg = BrandKitDialog(self.config.get_all(), self)
        if dlg.exec():
            self.config.update(dlg.get_brand_kit())
            handle = self.config.get("brand_handle", "")
            self._status_bar.showMessage(f"🎨 Brand Kit updated ({handle or 'No watermark handle'})")

    def _open_storyboard_editor(self) -> None:
        if self._gen_thread is not None and self._gen_thread.isRunning():
            QMessageBox.information(self, "Generation In Progress", "Wait for video generation to finish before editing Storyboard.")
            return
        valid, err = self._validate_inputs()
        if not valid:
            QMessageBox.warning(self, "Missing Input", err)
            return
        params = self._collect_params(preview_mode=False)
        cur_fp = (params.get("topic", ""), params.get("script", ""))
        if self._edited_scenes and self._scenes_source_fingerprint != ("", "") and self._scenes_source_fingerprint != cur_fp:
            # Discard stale scenes belonging to an older script/project
            self._edited_scenes = []
            self._last_output_path = ""

        has_rendered_video = bool(self._last_output_path and os.path.isfile(self._last_output_path))
        if not has_rendered_video and not self._edited_scenes and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            ans = QMessageBox.question(
                self,
                "No Video Generated Yet",
                "No video has been generated yet for this script.\n\n"
                "Generate editable pre-render draft scenes from your script first?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return

        self._storyboard_btn.setEnabled(False)
        self._status_bar.showMessage("🎞 Generating interactive storyboard preview…")

        cis_active = self._cis_mode_active
        cis_cfg = self._cis_mode_panel.get_cis_settings()

        class _PlanWorker(QThread):
            planned = Signal(object, str)

            def __init__(self, planner_inst, p, is_cis, c_cfg) -> None:
                super().__init__()
                self._planner = planner_inst
                self._p = p
                self._is_cis = is_cis
                self._c_cfg = c_cfg

            def run(self) -> None:
                try:
                    script_txt = self._p["script"]
                    if not script_txt:
                        script_txt = self._planner.generate_script(
                            topic=self._p["topic"],
                            duration=self._p["duration"],
                            style=self._p["style"],
                        )
                    if self._is_cis:
                        from engine.cis_storyboard_planner import CISStoryboardPlanner
                        cis_p = CISStoryboardPlanner(llm_manager=self._planner.llm)
                        scenes_out = cis_p.plan(
                            script=script_txt,
                            name1=(self._p.get("speaker1") or {}).get("name", "Alex"),
                            name2=(self._p.get("speaker2") or {}).get("name", "Maya"),
                            topic=self._p["topic"],
                            accent_color=None if self._c_cfg.get("cis_accent_color") == "auto" else self._c_cfg.get("cis_accent_color"),
                            scene_density=str(self._c_cfg.get("cis_scene_density", "balanced")),
                            visual_style=str(self._c_cfg.get("cis_visual_style", "auto")),
                        )
                    else:
                        scenes_out = self._planner.plan_scenes(
                            script=script_txt,
                            name1=(self._p.get("speaker1") or {}).get("name", "Alex"),
                            name2=(self._p.get("speaker2") or {}).get("name", "Maya"),
                            topic=self._p["topic"],
                            duration=self._p["duration"],
                            style=self._p["style"],
                            format=self._p["format"],
                        )
                    self.planned.emit(scenes_out, script_txt)
                except Exception:
                    self.planned.emit([], "")

        worker = _PlanWorker(self.planner, params, cis_active, cis_cfg)
        self._storyboard_worker = worker
        worker.planned.connect(lambda scs, scr: self._on_storyboard_ready(scs, scr, params))
        worker.start()

    def _on_storyboard_ready(self, scenes: list[dict], resolved_script: str, params: dict) -> None:
        self._storyboard_btn.setEnabled(True)
        if resolved_script and not self._script_edit.toPlainText().strip():
            self._script_edit.setPlainText(resolved_script)
        if not scenes:
            QMessageBox.warning(self, "Storyboard Failed", "Could not generate storyboard scenes.")
            return
        if self._edited_scenes and self._scenes_source_fingerprint in (("", ""), (params.get("topic", ""), params.get("script", ""))):
            scenes = [dict(s) for s in self._edited_scenes]

        def _regen_single(idx: int, sc: dict) -> dict:
            from engine.procedural_scene_engine import ProceduralSceneEngine
            eng = ProceduralSceneEngine()
            narr = str(sc.get("narration", "") or params.get("topic", ""))
            fresh = eng.generate_scene_for_narration(narr, idx + int(sc.get("variant_seed", 42) or 42), len(scenes), topic=params.get("topic", ""))
            fresh["duration"] = sc.get("duration", fresh.get("duration", 3.0))
            fresh["scene_id"] = idx + 1
            return fresh

        has_rendered_video = bool(self._last_output_path and os.path.isfile(self._last_output_path))
        dlg = StoryboardDialog(
            scenes=scenes,
            style_id=params.get("style", "s1_rsa_whiteboard"),
            style_variant=params.get("style_variant") or None,
            cis_mode=self._cis_mode_active,
            projects_dir=self._projects_dir,
            regenerate_fn=_regen_single,
            llm_manager=self.llm,
            video_format=str(params.get("format", "1:1")),
            has_rendered_video=has_rendered_video,
            parent=self,
        )
        if dlg.exec():
            edited = dlg.get_edited_scenes()
            self._edited_scenes = edited
            self._scenes_source_fingerprint = (params.get("topic", ""), params.get("script", ""))
            self._autosave_session()
            if getattr(dlg, "wants_render", True):
                self._launch_generation(preview_mode=False, preplanned_scenes=edited)
            else:
                self._status_bar.showMessage(f"💾 Kept {len(edited)} edited storyboard scene(s) — ready to render.")

    def _on_regenerate_clicked(self) -> None:
        if self._last_params:
            params = self._collect_params(preview_mode=False)
            if self._cis_mode_active:
                self._start_cis_generation(params)
            else:
                self._start_generation(params)

    def _start_cis_generation(self, params: dict) -> None:
        """Launch CISPipeline for Cinematic Illustrated Stickman generation."""
        try:
            from engine.cis_pipeline import CISPipeline  # lazy import
        except ImportError as exc:
            QMessageBox.critical(
                self,
                "CIS Engine Not Found",
                f"Could not import CISPipeline:\n{exc}\n\n"
                "Make sure src/engine/cis_pipeline.py exists and all dependencies are installed.",
            )
            return

        # Merge CIS-specific settings into params
        cis_settings = self._cis_mode_panel.get_cis_settings()
        cis_auto = bool(cis_settings.get("cis_auto_speed", False))
        voice_auto = bool(params.get("auto_voice_speed", False))
        # Auto speed only applies when both or user specifically enabled it, never overriding manual speed
        auto_spd = bool(cis_auto and voice_auto)
        params = {**params, **cis_settings, "auto_voice_speed": auto_spd, "style": "cis_illustrated",
                  "cis_visual_style": cis_settings.get("cis_visual_style", "auto")}

        self._preview_player.stop()
        self._generate_btn.setEnabled(False)
        self._generate_btn.setText("⏳  Illustrating…")
        self._preview_render_btn.setEnabled(False)
        self._storyboard_btn.setEnabled(False)

        cis_pipeline = CISPipeline(
            llm_manager=self.llm,
            tts_manager=self.tts,
            output_dir=self.config.get_output_dir(),
            temp_dir=self.config.get_temp_dir(),
        )
        self._active_cis_pipeline = cis_pipeline

        self._progress_dlg = ProgressDialog(self)
        self._progress_dlg.setWindowTitle(
            "Rendering Fast Illustrated Preview…" if params.get("preview_mode") else "Generating Cinematic Illustrated Video…"
        )
        self._progress_dlg.cancel_requested.connect(cis_pipeline.cancel)

        self._gen_thread = GenerationThread(cis_pipeline, params)
        self._gen_thread.stage_updated.connect(self._progress_dlg.update_stage)
        self._gen_thread.log_added.connect(self._progress_dlg.add_log)
        self._gen_thread.completed.connect(self._on_cis_generation_complete)
        self._gen_thread.start()

        self._progress_dlg.exec()

    def _on_cis_generation_complete(self, success: bool, output_path: str) -> None:
        """Handle CIS generation completion — delegate then restore button label."""
        self._on_generation_complete(success, output_path)
        if self._cis_mode_active:
            self._generate_btn.setText("✦  Generate Illustrated Video")

    def _start_generation(self, params: dict) -> None:
        self._preview_player.stop()
        self._generate_btn.setEnabled(False)
        self._generate_btn.setText("⏳  Generating…")
        self._preview_render_btn.setEnabled(False)
        self._storyboard_btn.setEnabled(False)

        self._progress_dlg = ProgressDialog(self)
        self._progress_dlg.setWindowTitle(
            "Rendering Fast Preview…" if params.get("preview_mode") else "Generating MP4 Video…"
        )
        self._progress_dlg.cancel_requested.connect(self.pipeline.cancel)

        self._gen_thread = GenerationThread(self.pipeline, params)
        self._gen_thread.stage_updated.connect(self._progress_dlg.update_stage)
        self._gen_thread.log_added.connect(self._progress_dlg.add_log)
        self._gen_thread.completed.connect(self._on_generation_complete)
        self._gen_thread.start()

        self._progress_dlg.exec()

    def _on_generation_complete(self, success: bool, output_path: str) -> None:
        self._generate_btn.setEnabled(True)
        self._generate_btn.setText("🎬  Generate Video")
        self._preview_render_btn.setEnabled(True)
        self._storyboard_btn.setEnabled(True)

        if self._progress_dlg:
            self._progress_dlg.mark_complete(success, output_path)

        if success and output_path:
            self._last_output_path = output_path
            self._regen_btn.setEnabled(True)
            active_pipe = getattr(self, "_active_cis_pipeline", None) if self._cis_mode_active else self.pipeline
            last_script = getattr(active_pipe, "last_script_used", "") or getattr(self.pipeline, "last_script_used", "")
            if last_script and not self._script_edit.toPlainText().strip():
                self._script_edit.setPlainText(last_script)
            last_scenes = getattr(active_pipe, "last_scenes_used", None) or getattr(self.pipeline, "last_scenes_used", None)
            if isinstance(last_scenes, list) and last_scenes:
                self._edited_scenes = [dict(s) for s in last_scenes]
                self._scenes_source_fingerprint = (self._topic_edit.text().strip(), self._script_edit.toPlainText().strip())
            # Styled success path label
            fname = os.path.basename(output_path)
            self._output_path_lbl.setText(f"✅  Saved: {fname}")
            self._output_path_lbl.setStyleSheet(
                "color: #22C55E; font-size: 11px; background: #0D2010; "
                "border: 1px solid #166534; border-radius: 6px; padding: 4px 10px;"
            )
            self._output_path_lbl.setToolTip(output_path)
            self._preview_player.load_video(output_path)
            self._tabs.setCurrentIndex(3)  # Switch to Preview & Export tab

            if not (self._last_params or {}).get("preview_mode"):
                self._save_project_record(self._last_params or {}, output_path)

    # ------------------------------------------------------------------
    # Projects, Settings, Status
    # ------------------------------------------------------------------

    def _collect_project_state(self, output_path: str = "") -> dict[str, Any]:
        params = self._collect_params(preview_mode=False)
        params["output_path"] = output_path or self._last_output_path
        params["preplanned_scenes"] = list(self._edited_scenes)
        if getattr(self, "_scene_graph", None):
            params["scene_graph"] = self._scene_graph
        return params

    def _autosave_session(self) -> None:
        try:
            from utils.project_store import write_autosave
            write_autosave(self._projects_dir, self._collect_project_state())
        except Exception:
            pass

    def _check_crash_recovery_startup(self) -> None:
        try:
            from utils.project_store import check_crash_recovery
            rec = check_crash_recovery(self._projects_dir)
            if not rec:
                return
            self._recoverable_session = rec
            self._status_bar.showMessage("Recoverable unsaved project found (use recover_session).")
            if not getattr(self, "_allow_startup_prompts", True):
                return
            if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
                return
            # Defer prompt until after MainWindow.show() and splash.finish(window) so modal box cannot hide behind splash
            QTimer.singleShot(250, self._prompt_crash_recovery)
        except Exception:
            pass

    def _prompt_crash_recovery(self) -> None:
        try:
            rec = self._recoverable_session
            if not rec or not getattr(self, "_allow_startup_prompts", True) or not self.isVisible():
                return
            self.raise_()
            self.activateWindow()
            ans = QMessageBox.question(
                self,
                "Crash Recovery",
                f"Recover unsaved work from '{rec.get('topic') or 'Untitled'}'?",
                QMessageBox.Yes | QMessageBox.No,
            )
            self.recover_session(restore=(ans == QMessageBox.Yes))
        except Exception:
            pass

    def recover_session(self, restore: bool = True) -> bool:
        """Restore or clear an un-closed autosave session safely."""
        from utils.project_store import mark_clean_shutdown
        rec = self._recoverable_session
        self._recoverable_session = None
        if not rec or not restore:
            mark_clean_shutdown(self._projects_dir)
            return False
        self._apply_loaded_project_data(rec)
        self._status_bar.showMessage("Recovered previous unsaved project session.")
        return True

    def save_current_project(self, snapshot_label: str = "Manual Save") -> Optional[Path]:
        try:
            from utils.project_store import save_project
            state = self._collect_project_state()
            saved = save_project(
                self._projects_dir,
                state,
                project_path=self._current_project_path,
                snapshot_label=snapshot_label,
            )
            self._current_project_path = saved
            self.config.add_recent_project(str(saved))
            self._refresh_recent_projects()
            self._status_bar.showMessage(f"💾 Saved project: {saved.name}")
            return saved
        except Exception as exc:
            logger.debug("Could not save project: %s", exc)
            return None

    def _apply_loaded_project_data(self, data: dict[str, Any]) -> None:
        self._topic_edit.setText(data.get("topic", ""))
        self._script_edit.setPlainText(data.get("script", ""))
        self._style_selector.set_selected_style(
            data.get("style", "s1_rsa_whiteboard"),
            variant=data.get("style_variant") or None,
        )
        if data.get("voice_id"):
            self._voice_panel.set_selected_voice(data["voice_id"])
        self._edited_scenes = list(data.get("preplanned_scenes") or [])
        self._scenes_source_fingerprint = (str(data.get("topic", "")).strip(), str(data.get("script", "")).strip())
        self._scene_graph = data.get("scene_graph")
        out = data.get("output_path", "")
        if out and os.path.exists(out):
            self._last_output_path = out
            self._output_path_lbl.setText(f"Project video: {os.path.basename(out)}")
            self._output_path_lbl.setStyleSheet(
                "color: #8B949E; font-size: 11px; background: transparent;"
            )
            self._output_path_lbl.setToolTip(out)
            self._preview_player.load_video(out)

    def _save_project_record(self, params: dict, output_path: str) -> None:
        try:
            from utils.project_store import save_project
            self.config.add_recent_topic(params.get("topic", ""))
            if params.get("script"):
                self.config.add_recent_script(params["script"])
            state = dict(params, output_path=output_path, preplanned_scenes=params.get("preplanned_scenes") or self._edited_scenes)
            fname = save_project(
                self._projects_dir,
                state,
                project_path=self._current_project_path,
                snapshot_label="Exported MP4",
            )
            self._current_project_path = fname
            self.config.add_recent_project(str(fname))
            self._refresh_recent_projects()
        except Exception as exc:
            logger.debug("Could not save project record: %s", exc)

    def _refresh_recent_projects(self) -> None:
        self._recent_combo.blockSignals(True)
        self._recent_combo.clear()
        self._recent_combo.addItem("— Select recent project —", "")
        files = list(self._projects_dir.glob("*.stickproj")) + list(self._projects_dir.glob("project_*.json"))
        from utils.app_paths import get_install_dir
        legacy_dir = get_install_dir() / "projects"
        if legacy_dir.is_dir() and legacy_dir != self._projects_dir:
            files = files + list(legacy_dir.glob("*.stickproj")) + list(legacy_dir.glob("project_*.json"))
        files = sorted(files, key=lambda p: p.stat().st_mtime if p.is_file() else 0.0, reverse=True)[:12]
        for f in files:
            try:
                with open(f, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                label = f"{data.get('topic', 'Untitled')[:28]} ({data.get('duration', 30)}s)"
                self._recent_combo.addItem(label, str(f))
            except Exception:
                continue
        self._recent_combo.blockSignals(False)

    def _on_load_recent_project(self, idx: int) -> None:
        path = self._recent_combo.itemData(idx)
        if not path or not os.path.exists(path):
            return
        try:
            from utils.project_store import load_project
            data = load_project(path)
            self._current_project_path = Path(path)
            self._apply_loaded_project_data(data)
        except Exception as exc:
            logger.warning("Failed to load recent project: %s", exc)

    def show_settings(self) -> None:
        dlg = SettingsDialog(self, llm_manager=self.llm, tts_manager=self.tts, config_manager=self.config)
        dlg.voices_updated.connect(self._populate_voices)
        dlg.load_settings(self.config.get_all())
        if dlg.exec():
            updates = dlg.get_settings()
            self.config.update(updates)
            # Sync updated voice speed and settings to VoicePanel immediately
            if "default_speed" in updates:
                new_spd = float(updates["default_speed"])
                new_pit = int(updates.get("default_pitch", self.config.get("default_pitch", 0)))
                new_vol = int(updates.get("default_tts_volume", self.config.get("default_tts_volume", 100)))
                self._voice_panel.set_voice_settings(speed=new_spd, pitch=new_pit, volume=new_vol)
            if updates.get("default_voice"):
                self._voice_panel.set_selected_voice(updates.get("default_voice"))
            # Apply updated runtime config
            if updates.get("llm_model") == "auto":
                self.llm.default_model = self.llm.get_recommended_model()
            else:
                self.llm.default_model = updates.get("llm_model")
            self.llm.context_window = int(updates.get("llm_context_window", 2048))
            self.llm.default_temperature = float(updates.get("llm_temperature", 0.7))
            self.llm.gpu_layers_pref = int(updates.get("llm_gpu_layers", -1))
            self.llm.use_mmap = bool(updates.get("llm_use_mmap", True))
            self.pipeline._encoder.use_hardware = bool(updates.get("use_hardware_encoding", True))
            if updates.get("output_dir"):
                self.pipeline.output_dir = Path(self.config.get_output_dir())
            self._check_ai_status()

    def _show_about_dialog(self) -> None:
        license_html = (
            "<div style='background:#0D1117; border:1px solid #30363D; border-radius:6px; padding:10px; margin-top:8px; font-size:11px; color:#C9D1D9; font-family:Consolas, monospace;'>"
            "<b style='color:#58A6FF;'>MIT License</b><br><br>"
            "Copyright (c) 2026 Atharv Hatwar<br><br>"
            "Permission is hereby granted, free of charge, to any person obtaining a copy "
            "of this software and associated documentation files (the 'Software'), to deal "
            "in the Software without restriction, including without limitation the rights "
            "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell "
            "copies of the Software, and to permit persons to whom the Software is "
            "furnished to do so.<br><br>"
            "THE SOFTWARE IS PROVIDED 'AS IS', WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.<br><br>"
            "<i style='color:#8B949E;'>Open Source • Released under the MIT License</i>"
            "</div>"
        )
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"<h2 style='color:#A78BFA; margin-bottom:2px;'>🎬 {APP_NAME} v{APP_VERSION}</h2>"
            "<p><b style='font-size:14px; color:#38BDF8;'>Created by Atharv Hatwar</b><br>"
            "<a style='color:#A78BFA;' href='https://github.com/atharv01h'>GitHub Profile (@atharv01h)</a> &bull; "
            "<a style='color:#38BDF8;' href='https://github.com/atharv01h/Stickman-Studio'>Repository</a></p>"
            "<p>A professional, 100% offline, local automated video generation suite.</p>"
            "<hr style='border:1px solid #30363D;'>"
            "<p><b>Core Capabilities:</b></p>"
            "<ul style='margin-left:-15px; color:#E2E8F0;'>"
            "<li><b>13 Style Packs</b> — S1-S6 Creator & S7-S13 Artistic & Storyteller</li>"
            "<li><b>Embedded In-Process AI Director</b> — Native Python scene planning (Zero Ollama required)</li>"
            "<li><b>Procedural Script-to-Scene Metaphor Engine</b> — Topic-aligned environments</li>"
            "<li><b>Dynamic Character & Animal Kinematics</b> — Real physics, props & pets</li>"
            "<li><b>AI Backgrounds & Objects</b> — Contextual scenery tailored to every script</li>"
            "<li><b>Smart Video Director</b> — Dynamic camera cuts, kinetic callouts & sound effects</li>"
            "<li><b>Local Neural Voices & Sound Stems</b> — Sidechain ducking & crisp audio</li>"
            "</ul>"
            + license_html
        )

    def _show_maintenance_menu(self) -> None:
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        act_diag = menu.addAction("🩺 System Diagnostics")
        act_rep = menu.addAction("🛠 Repair / Verify Dependencies & Models")
        act_upd = menu.addAction("🔄 Check for Updates (GitHub Releases)")
        chosen = menu.exec(self._maint_btn.mapToGlobal(self._maint_btn.rect().bottomLeft()))
        if chosen == act_diag:
            from ui.diagnostics_dialog import DiagnosticsDialog
            DiagnosticsDialog(self).exec()
        elif chosen == act_rep:
            from ui.setup_repair_dialog import SetupRepairDialog
            SetupRepairDialog(mode="repair", parent=self).exec()
            self._populate_voices()
        elif chosen == act_upd:
            from ui.update_dialog import UpdateDialog
            UpdateDialog(self).exec()

    def _maybe_check_updates_weekly(self) -> None:
        """Optional lightweight weekly check (never continuous polling)."""
        now = time.time()
        last = float(self.config.get("last_update_check_ts", 0) or 0)
        if now - last < 7 * 86400:
            return
        self.config.set("last_update_check_ts", now)

        class _SilentUpdateWorker(QThread):
            found = Signal(object)
            def run(self) -> None:
                from utils.updater import check_latest_release
                info = check_latest_release(timeout=5.0)
                if info.update_available:
                    self.found.emit(info)

        self._upd_worker = _SilentUpdateWorker(self)
        self._upd_worker.found.connect(lambda info: self._status_bar.showMessage(
            f"🔄 Update available: v{info.latest_version} — click '🛠 Repair / Update' to review."
        ))
        self._upd_worker.start()

    def _check_ai_status(self) -> None:
        if self._status_worker is not None and self._status_worker.isRunning():
            return
        self._status_worker = _StatusCheckWorker(self.llm, self.tts, self)
        self._status_worker.status_ready.connect(self._on_status_ready)
        self._status_worker.start()

    def _on_status_ready(self, msg: str) -> None:
        if not self._cis_mode_active:
            self._status_bar.showMessage(msg)

    def _load_settings(self) -> None:
        if self.config.get("last_topic"):
            self._topic_edit.setText(self.config.get("last_topic"))
        if self.config.get("last_script"):
            self._script_edit.setPlainText(self.config.get("last_script"))

        self._style_selector.set_selected_style(
            self.config.get("default_style", "auto"),
            variant=self.config.get("default_style_variant") or None,
        )
        vs_speed = float(self.config.get("default_speed", 1.0))
        vs_pitch = int(self.config.get("default_pitch", 0))
        vs_vol = int(self.config.get("default_tts_volume", 100))
        vs_auto = bool(self.config.get("default_auto_speed", True))
        vs_dial = bool(self.config.get("dialogue_mode", False))
        n1_saved = str(self.config.get("speaker1", "Alex") or "Alex")
        n2_saved = str(self.config.get("speaker2", "Maya") or "Maya")
        addr_saved = bool(self.config.get("address_by_name", True))
        acoust_saved = bool(self.config.get("acoustic_mastering", True))
        self._voice_panel.set_voice_settings(
            vs_speed, vs_pitch, vs_vol,
            auto_speed=vs_auto,
            dialogue_mode=vs_dial,
            speaker1_name=n1_saved,
            speaker2_name=n2_saved,
            address_by_name=addr_saved,
            acoustic_mastering=acoust_saved,
        )
        self._script_edit.set_dialogue_mode(vs_dial)
        self._script_edit.set_speaker_names(n1_saved, n2_saved)
        self._cis_mode_panel.set_cis_settings({
            "cis_accent_color": self.config.get("cis_accent_color", "auto"),
            "cis_visual_style": self.config.get("cis_visual_style", "auto"),
            "cis_scene_density": self.config.get("cis_scene_density", "balanced"),
            "cis_illustration_mode": "lcm" if self.config.get("default_bg_engine") == "lcm" else self.config.get("cis_illustration_mode", "pil"),
            "cis_auto_speed": vs_auto,
            "cis_enable_cta": bool(self.config.get("cis_enable_cta", False)),
            "cis_cta_text": self.config.get("cis_cta_text", "Follow this page"),
            "cis_cta_audio_text": self.config.get("cis_cta_audio_text", "Follow this page for more insights like this."),
        })

        saved_dur = int(self.config.get("default_duration", 30))
        matched_dur = False
        for i in range(self._duration_combo.count()):
            if self._duration_combo.itemData(i) == saved_dur:
                self._duration_combo.setCurrentIndex(i)
                matched_dur = True
                break
        if not matched_dur:
            self._duration_combo.setCurrentIndex(self._duration_combo.count() - 1)
            self._custom_dur_spin.setValue(saved_dur)
            self._custom_dur_spin.show()

        saved_fmt = self.config.get("default_format", "9:16")
        for i in range(self._format_combo.count()):
            if self._format_combo.itemData(i) == saved_fmt:
                self._format_combo.setCurrentIndex(i)
                break

        saved_res = self.config.get("default_resolution", "1080p")
        self._res_combo.setCurrentIndex(1 if "720" in str(saved_res) else 0)
        self._fps_combo.setCurrentIndex(1 if int(self.config.get("default_fps", 24)) == 30 else 0)

        saved_bg = self.config.get("default_bg_engine", "procedural")
        for i in range(self._bg_engine_combo.count()):
            if self._bg_engine_combo.itemData(i) == saved_bg:
                self._bg_engine_combo.setCurrentIndex(i)
                break
        self._cis_mode_panel.set_illustration_mode("lcm" if saved_bg == "lcm" else "pil")

        saved_music = self.config.get("default_music_style", "auto")
        for i in range(self._music_combo.count()):
            if self._music_combo.itemData(i) == saved_music:
                self._music_combo.setCurrentIndex(i)
                break

        self._voice_vol_slider.setValue(int(self.config.get("default_voice_volume", 100)))
        self._music_vol_slider.setValue(int(self.config.get("default_music_volume", 25)))
        self._sfx_vol_slider.setValue(int(self.config.get("default_sfx_volume", 65)))
        self._fade_in_slider.setValue(int(self.config.get("audio_fade_in_ds", 5)))
        self._fade_out_slider.setValue(int(self.config.get("audio_fade_out_ds", 5)))

        self._mode_as_is.setChecked(True)

        saved_cap = self.config.get("default_caption_style", "bold_social")
        for i in range(self._cap_style_combo.count()):
            if self._cap_style_combo.itemData(i) == saved_cap:
                self._cap_style_combo.setCurrentIndex(i)
                break
        saved_font = self.config.get("caption_font_name", "Arial Bold")
        idx_font = self._cap_font_combo.findText(saved_font)
        if idx_font >= 0:
            self._cap_font_combo.setCurrentIndex(idx_font)
        saved_pos = self.config.get("caption_position", "auto")
        for i in range(self._cap_pos_combo.count()):
            if self._cap_pos_combo.itemData(i) == saved_pos:
                self._cap_pos_combo.setCurrentIndex(i)
                break
        self._cap_size_spin.setValue(int(self.config.get("caption_font_size", 38)))
        self._check_script_length()

    def _save_settings(self) -> None:
        vs = self._voice_panel.get_voice_settings()
        mode = "auto_generate" if self._mode_auto.isChecked() else ("improve" if self._mode_improve.isChecked() else "use_as_is")
        self.config.update({
            "last_topic": self._topic_edit.text().strip(),
            "last_script": self._script_edit.toPlainText().strip(),
            "script_mode": mode,
            "default_style": self._style_selector.get_selected_style(),
            "default_style_variant": self._style_selector.get_selected_variant(),
            "default_voice": vs.get("voice_id", ""),
            "default_speed": vs.get("speed", 1.0),
            "default_auto_speed": bool(vs.get("auto_speed", False)),
            "default_pitch": vs.get("pitch", 0),
            "dialogue_mode": bool(vs.get("dialogue_mode", False)),
            "speaker1": (vs.get("speaker1") or {}).get("name", "Alex"),
            "speaker2": (vs.get("speaker2") or {}).get("name", "Maya"),
            "address_by_name": bool(vs.get("address_by_name", True)),
            "acoustic_mastering": bool(vs.get("acoustic_mastering", True)),
            "cis_accent_color": self._cis_mode_panel.get_cis_settings().get("cis_accent_color", "auto"),
            "cis_visual_style": self._cis_mode_panel.get_cis_settings().get("cis_visual_style", "auto"),
            "cis_scene_density": self._cis_mode_panel.get_cis_settings().get("cis_scene_density", "balanced"),
            "cis_illustration_mode": self._cis_mode_panel.get_cis_settings().get("cis_illustration_mode", "pil"),
            "cis_enable_cta": bool(self._cis_mode_panel.get_cis_settings().get("cis_enable_cta", False)),
            "cis_cta_text": self._cis_mode_panel.get_cis_settings().get("cis_cta_text", "Follow this page"),
            "cis_cta_audio_text": self._cis_mode_panel.get_cis_settings().get("cis_cta_audio_text", ""),
            "default_tts_volume": vs.get("volume", 100),
            "default_duration": self._get_selected_duration(),
            "default_format": self._format_combo.currentData() or "9:16",
            "default_resolution": "720p" if "720" in str(self._res_combo.currentData()) else "1080p",
            "default_fps": int(self._fps_combo.currentData() or 24),
            "default_bg_engine": self._bg_engine_combo.currentData() or "procedural",
            "default_music_style": self._music_combo.currentData() or "auto",
            "default_voice_volume": self._voice_vol_slider.value(),
            "default_music_volume": self._music_vol_slider.value(),
            "default_sfx_volume": self._sfx_vol_slider.value(),
            "audio_fade_in_ds": self._fade_in_slider.value(),
            "audio_fade_out_ds": self._fade_out_slider.value(),
            "default_caption_style": self._cap_style_combo.currentData() or "bold_social",
            "caption_font_name": self._cap_font_combo.currentText(),
            "caption_font_size": self._cap_size_spin.value(),
            "caption_position": self._cap_pos_combo.currentData() or "auto",
            "caption_highlight_color": self._highlight_color,
            "window_width": self.width(),
            "window_height": self.height(),
            "window_x": self.x(),
            "window_y": self.y(),
        })

    def cleanup_workers(self) -> None:
        """Stop timers and wait gracefully for all background worker threads before exit."""
        self._startup_status.stop()
        self._startup_update.stop()
        if hasattr(self, "_status_timer"):
            self._status_timer.stop()
        if hasattr(self, "_autosave_timer"):
            self._autosave_timer.stop()
        if hasattr(self, "_script_len_timer"):
            self._script_len_timer.stop()
        if hasattr(self, "_preview_player"):
            self._preview_player.stop()
        if hasattr(self, "_batch_panel"):
            self._batch_panel.stop_worker()
        if hasattr(self, "_style_selector") and hasattr(self._style_selector, "stop_worker"):
            self._style_selector.stop_worker()
        if self._status_worker and self._status_worker.isRunning():
            self._status_worker.wait(1000)
        if self._preview_worker and self._preview_worker.isRunning():
            self._preview_worker.wait(1000)
        if self._storyboard_worker and self._storyboard_worker.isRunning():
            self._storyboard_worker.wait(1000)
        if self._gen_thread and self._gen_thread.isRunning():
            self.pipeline.cancel()
            if getattr(self, "_active_cis_pipeline", None):
                self._active_cis_pipeline.cancel()
            self._gen_thread.wait(3000)
        if self._script_thread and self._script_thread.isRunning():
            self._script_thread.wait(1500)
        if getattr(self, "_upd_worker", None) and self._upd_worker.isRunning():
            self._upd_worker.wait(1000)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.cleanup_workers()
        self._save_settings()
        try:
            from utils.project_store import mark_clean_shutdown
            mark_clean_shutdown(self._projects_dir)
        except Exception:
            pass
        super().closeEvent(event)
