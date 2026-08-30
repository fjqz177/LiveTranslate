"""VAD / ASR tab: engine selection, devices, VAD thresholds and timing."""

from pathlib import Path
from typing import ClassVar

from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import LANGUAGES, t
from livetranslate.modeling.manager import (
    DEFAULT_FUNASR_MODEL,
    format_size,
    funasr_model_options,
    funasr_supports_padding,
    list_local_faster_whisper_models,
    normalize_funasr_model_key,
    resolve_custom_whisper_model,
)
from livetranslate.modeling.registry import WHISPER_SIZES
from livetranslate.ui.panel._tab_base import TabBase


class VadTab(TabBase):
    engine_install_finished = pyqtSignal()
    runtime_progress = pyqtSignal(str)

    # combo index -> ENGINE_REGISTRY id (kept in sync with the addItems list)
    _ENGINE_IDS: ClassVar[list[str]] = [
        "faster-whisper",
        "sensevoice-funasr",
        "anime-whisper",
        "remote",
    ]

    def __init__(self, panel):
        super().__init__(panel)
        layout = QVBoxLayout(self)
        s = self.settings

        asr_group = QGroupBox(t("group_asr_engine"))
        asr_layout = QGridLayout(asr_group)
        asr_layout.setColumnStretch(0, 1)
        asr_layout.setColumnMinimumWidth(1, 180)

        self._asr_engine = QComboBox()
        self._asr_engine.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self._asr_engine.addItems(
            [
                f"[{t('asr_accurate')}] Whisper (faster-whisper)",
                f"[{t('asr_fast')}] FunASR",
                "Anime-Whisper (ja, anime/galgame)",
                "Remote Whisper (remote GPU server)",
            ]
        )
        engine_map_idx = {
            "whisper": 0,
            "funasr": 1,
            "anime-whisper": 2,
            "remote-whisper": 3,
        }
        engine_idx = engine_map_idx.get(s.get("asr_engine"), 0)
        self._asr_engine.setCurrentIndex(engine_idx)
        asr_layout.addWidget(QLabel(t("label_engine")), 0, 0)
        asr_layout.addWidget(self._asr_engine, 0, 1)
        self._asr_engine.currentIndexChanged.connect(self.auto_save)

        # Engine availability + one-click dependency install (§3.2/ADR-006).
        # The status row is placed inside the engine group, right under the
        # engine picker it describes (not floating above the group).
        # Engine runtime card (SelfServe P1-B5): hardware/variant state,
        # install/switch/remove actions and the dependency mirror picker.
        # Frozen builds install variants via the embedded uv; dev builds keep
        # the uv sync flow. The old disabled-button placeholder is gone.
        self._engine_status_label = QLabel()
        self._engine_status_label.setObjectName("hintLabel")
        self._engine_status_label.setWordWrap(True)
        self._engine_install_btn = QPushButton(t("btn_install_engine"))
        self._engine_install_btn.hide()
        self._engine_install_btn.clicked.connect(self._install_engine_deps)
        self.engine_install_finished.connect(self._on_engine_install_finished)
        self._runtime_switch_btn = QPushButton(t("runtime_btn_switch"))
        self._runtime_switch_btn.hide()
        self._runtime_switch_btn.clicked.connect(self._switch_variant)
        self._runtime_remove_btn = QPushButton(t("runtime_btn_remove"))
        self._runtime_remove_btn.hide()
        self._runtime_remove_btn.clicked.connect(self._remove_variant)
        self._runtime_mirror = QComboBox()
        self._runtime_mirror.addItem(t("runtime_mirror_auto"), "auto")
        self._runtime_mirror.addItem(t("runtime_mirror_official"), "official")
        self._runtime_mirror.addItem(t("runtime_mirror_tsinghua"), "tsinghua")
        self._runtime_mirror.addItem(t("runtime_mirror_aliyun"), "aliyun")
        mirror = s.get("engine_runtime", {}).get("mirror", "auto")
        idx = self._runtime_mirror.findData(mirror)
        self._runtime_mirror.setCurrentIndex(idx if idx >= 0 else 0)
        self._runtime_mirror.currentIndexChanged.connect(self._on_mirror_changed)
        self._engine_status_row = QWidget()
        status_row = QHBoxLayout(self._engine_status_row)
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.addWidget(self._engine_status_label, 1)
        status_row.addWidget(self._runtime_mirror)
        status_row.addWidget(self._engine_install_btn)
        status_row.addWidget(self._runtime_switch_btn)
        status_row.addWidget(self._runtime_remove_btn)
        self._refresh_engine_status()
        self._asr_engine.currentIndexChanged.connect(lambda _i: self._refresh_engine_status())

        self._asr_lang = QComboBox()
        for code, native in LANGUAGES:
            label = t("asr_lang_auto") if code == "auto" else native
            self._asr_lang.addItem(f"{code} - {label}", code)
        lang = s.get("asr_language", self.config["asr"].get("language", "auto"))
        idx = self._asr_lang.findData(lang)
        if idx >= 0:
            self._asr_lang.setCurrentIndex(idx)
        asr_layout.addWidget(QLabel(t("label_language_hint")), 1, 0)
        asr_layout.addWidget(self._asr_lang, 1, 1)
        self._asr_lang.currentIndexChanged.connect(self.auto_save)
        self._asr_lang.currentIndexChanged.connect(self._on_asr_lang_combo_changed)

        self._asr_device = QComboBox()
        devices = ["cuda", "cpu"]
        try:
            import torch

            for i in range(torch.cuda.device_count()):
                name = torch.cuda.get_device_name(i)
                devices.insert(i, f"cuda:{i} ({name})")
            if torch.cuda.device_count() > 0:
                devices = [d for d in devices if d != "cuda"]
        except Exception:
            pass
        self._asr_device.addItems(devices)
        saved_dev = s.get("asr_device", self.config["asr"].get("device", "cuda"))
        for i in range(self._asr_device.count()):
            if self._asr_device.itemText(i).startswith(saved_dev):
                self._asr_device.setCurrentIndex(i)
                break
        asr_layout.addWidget(QLabel(t("label_device")), 2, 0)
        asr_layout.addWidget(self._asr_device, 2, 1)
        self._asr_device.currentIndexChanged.connect(self.auto_save)

        self._funasr_model_label = QLabel(t("label_funasr_model"))
        self._funasr_model_combo = QComboBox()
        for key, display_name in funasr_model_options():
            self._funasr_model_combo.addItem(display_name, key)
        saved_funasr_model = normalize_funasr_model_key(s.get("funasr_model", DEFAULT_FUNASR_MODEL))
        funasr_idx = self._funasr_model_combo.findData(saved_funasr_model)
        if funasr_idx >= 0:
            self._funasr_model_combo.setCurrentIndex(funasr_idx)
        self._funasr_model_combo.currentIndexChanged.connect(self._on_funasr_model_changed)
        asr_layout.addWidget(self._funasr_model_label, 3, 0)
        asr_layout.addWidget(self._funasr_model_combo, 3, 1)

        self._whisper_pad_label = QLabel(t("label_whisper_padding"))
        self._whisper_pad_seconds = QDoubleSpinBox()
        self._whisper_pad_seconds.setRange(0.0, 5.0)
        self._whisper_pad_seconds.setDecimals(2)
        self._whisper_pad_seconds.setSingleStep(0.1)
        try:
            whisper_pad_seconds = float(s.get("whisper_pad_seconds", 0.5))
        except (TypeError, ValueError):
            whisper_pad_seconds = 0.5
        self._whisper_pad_seconds.setValue(whisper_pad_seconds)
        self._whisper_pad_seconds.setSuffix(" s")
        self._whisper_pad_seconds.setSpecialValueText(t("whisper_padding_off"))
        self._whisper_pad_seconds.setToolTip(t("whisper_padding_tooltip"))
        asr_layout.addWidget(self._whisper_pad_label, 4, 0)
        asr_layout.addWidget(self._whisper_pad_seconds, 4, 1)
        self._whisper_pad_seconds.valueChanged.connect(self.auto_save)

        self._sensevoice_pad_label = QLabel(t("label_sensevoice_padding"))
        self._sensevoice_pad_seconds = QDoubleSpinBox()
        self._sensevoice_pad_seconds.setRange(0.0, 5.0)
        self._sensevoice_pad_seconds.setDecimals(2)
        self._sensevoice_pad_seconds.setSingleStep(0.1)
        try:
            sensevoice_pad_seconds = float(s.get("sensevoice_pad_seconds", 0.5))
        except (TypeError, ValueError):
            sensevoice_pad_seconds = 0.5
        self._sensevoice_pad_seconds.setValue(sensevoice_pad_seconds)
        self._sensevoice_pad_seconds.setSuffix(" s")
        self._sensevoice_pad_seconds.setSpecialValueText(t("sensevoice_padding_off"))
        self._sensevoice_pad_seconds.setToolTip(t("sensevoice_padding_tooltip"))
        asr_layout.addWidget(self._sensevoice_pad_label, 5, 0)
        asr_layout.addWidget(self._sensevoice_pad_seconds, 5, 1)
        self._sensevoice_pad_seconds.valueChanged.connect(self.auto_save)

        self._audio_device = QComboBox()
        self._audio_device.addItem(t("audio_disabled"))
        self._audio_device.addItem(t("system_default"))
        try:
            from livetranslate.audio.registry import list_outputs

            for dev in list_outputs():
                self._audio_device.addItem(dev.name)
        except Exception:
            pass
        saved_audio = s.get("audio_device")
        if saved_audio == "__disabled__":
            self._audio_device.setCurrentIndex(0)
        elif saved_audio:
            idx = self._audio_device.findText(saved_audio)
            if idx >= 0:
                self._audio_device.setCurrentIndex(idx)
        else:
            self._audio_device.setCurrentIndex(1)  # system default
        asr_layout.addWidget(QLabel(t("label_audio")), 6, 0)
        asr_layout.addWidget(self._audio_device, 6, 1)
        self._audio_device.currentIndexChanged.connect(self.auto_save)

        self._mic_device = QComboBox()
        self._mic_device.addItem(t("mic_disabled"))
        self._mic_device.addItem(t("system_default"))
        try:
            from livetranslate.audio.registry import list_inputs

            for dev in list_inputs():
                self._mic_device.addItem(dev.name)
        except Exception:
            pass
        saved_mic = s.get("mic_device")
        if saved_mic:
            if saved_mic in ("__default__", "default"):
                self._mic_device.setCurrentIndex(1)
            else:
                idx = self._mic_device.findText(saved_mic)
                if idx >= 0:
                    self._mic_device.setCurrentIndex(idx)
        asr_layout.addWidget(QLabel(t("label_mic")), 7, 0)
        asr_layout.addWidget(self._mic_device, 7, 1)
        self._mic_device.currentIndexChanged.connect(self.auto_save)

        self._hub_combo = QComboBox()
        self._hub_combo.addItems([t("hub_modelscope"), t("hub_huggingface")])
        saved_hub = s.get("hub", "ms")
        self._hub_combo.setCurrentIndex(0 if saved_hub == "ms" else 1)
        asr_layout.addWidget(QLabel(t("label_hub")), 8, 0)
        asr_layout.addWidget(self._hub_combo, 8, 1)
        self._hub_combo.currentIndexChanged.connect(self.auto_save)

        # Engine availability status lives inside the engine group, right
        # under the engine picker it describes.
        asr_layout.addWidget(self._engine_status_row, 10, 0, 1, 2)

        layout.addWidget(asr_group)

        # Whisper model download — only visible when engine is Whisper
        self._whisper_group = QGroupBox(t("group_download_whisper"))
        whisper_layout = QHBoxLayout(self._whisper_group)
        self._whisper_size_combo = QComboBox()
        saved_size = s.get("whisper_model_size", self.config["asr"].get("model_size", "medium"))
        self._populate_whisper_models(saved_size)
        self._whisper_size_combo.currentIndexChanged.connect(self._on_whisper_size_changed)
        whisper_layout.addWidget(self._whisper_size_combo)
        self._whisper_status = QLabel("")
        self._whisper_status.setProperty("status", "none")
        whisper_layout.addWidget(self._whisper_status, 1)
        self._whisper_dl_btn = QPushButton(t("btn_download_whisper"))
        self._whisper_dl_btn.clicked.connect(self._download_whisper)
        whisper_layout.addWidget(self._whisper_dl_btn)
        layout.addWidget(self._whisper_group)
        self._whisper_group.setVisible(engine_idx == 0)
        self._asr_engine.currentIndexChanged.connect(self._on_engine_changed_whisper_vis)
        self._on_engine_changed_whisper_vis(engine_idx)
        self._update_whisper_size_label()

        # Remote ASR server URL + optional token — only visible when the
        # engine is Remote Whisper. SEC-5: the token rides X-ASR-Token.
        self._remote_group = QGroupBox(t("group_remote_asr"))
        remote_layout = QVBoxLayout(self._remote_group)
        remote_row = QHBoxLayout()
        remote_row.addWidget(QLabel(t("label_remote_url")))
        self._remote_url_edit = QLineEdit(s.get("remote_asr_url", "http://127.0.0.1:8765"))
        self._remote_url_edit.setPlaceholderText("http://127.0.0.1:8765")
        self._remote_url_edit.editingFinished.connect(self.auto_save)
        remote_row.addWidget(self._remote_url_edit, 1)
        remote_layout.addLayout(remote_row)
        token_row = QHBoxLayout()
        token_row.addWidget(QLabel(t("label_remote_token")))
        self._remote_token_edit = QLineEdit(s.get("remote_asr_token", ""))
        self._remote_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._remote_token_edit.setToolTip(t("remote_token_hint"))
        self._remote_token_edit.editingFinished.connect(self.auto_save)
        token_row.addWidget(self._remote_token_edit, 1)
        remote_layout.addLayout(token_row)
        layout.addWidget(self._remote_group)
        self._remote_group.setVisible(engine_idx == 3)

        mode_group = QGroupBox(t("group_vad_mode"))
        mode_layout = QVBoxLayout(mode_group)
        self._vad_mode = QComboBox()
        self._vad_mode.addItems([t("vad_silero"), t("vad_energy"), t("vad_disabled")])
        mode_map = {"silero": 0, "energy": 1, "disabled": 2}
        self._vad_mode.setCurrentIndex(mode_map.get(s.get("vad_mode", "energy"), 1))
        self._vad_mode.currentIndexChanged.connect(self._on_vad_mode_changed)
        self._vad_mode.currentIndexChanged.connect(self.auto_save)
        mode_layout.addWidget(self._vad_mode)
        layout.addWidget(mode_group)

        silero_group = QGroupBox(t("group_silero_threshold"))
        silero_layout = QGridLayout(silero_group)
        self._vad_threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self._vad_threshold_slider.setRange(0, 100)
        vad_pct = int(s.get("vad_threshold", 0.5) * 100)
        self._vad_threshold_slider.setValue(vad_pct)
        self._vad_threshold_slider.valueChanged.connect(self._on_threshold_changed)
        self._vad_threshold_slider.sliderReleased.connect(self.auto_save)
        self._vad_threshold_label = QLabel(f"{vad_pct}%")
        self._vad_threshold_label.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        silero_layout.addWidget(QLabel(t("label_threshold")), 0, 0)
        silero_layout.addWidget(self._vad_threshold_slider, 0, 1)
        silero_layout.addWidget(self._vad_threshold_label, 0, 2)
        layout.addWidget(silero_group)

        energy_group = QGroupBox(t("group_energy_threshold"))
        energy_layout = QGridLayout(energy_group)
        self._energy_slider = QSlider(Qt.Orientation.Horizontal)
        self._energy_slider.setRange(1, 100)
        energy_pm = int(s.get("energy_threshold", 0.03) * 1000)
        self._energy_slider.setValue(energy_pm)
        self._energy_slider.valueChanged.connect(self._on_energy_changed)
        self._energy_slider.sliderReleased.connect(self.auto_save)
        self._energy_label = QLabel(f"{energy_pm}\u2030")
        self._energy_label.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        energy_layout.addWidget(QLabel(t("label_threshold")), 0, 0)
        energy_layout.addWidget(self._energy_slider, 0, 1)
        energy_layout.addWidget(self._energy_label, 0, 2)
        layout.addWidget(energy_group)

        timing_group = QGroupBox(t("group_timing"))
        timing_layout = QGridLayout(timing_group)
        timing_layout.setColumnStretch(0, 1)
        timing_layout.setColumnMinimumWidth(1, 180)
        self._min_speech = QDoubleSpinBox()
        self._min_speech.setRange(0.1, 5.0)
        self._min_speech.setSingleStep(0.1)
        self._min_speech.setValue(s.get("min_speech_duration", 2.0))
        self._min_speech.setSuffix(" s")
        self._min_speech.valueChanged.connect(self._on_timing_changed)
        self._min_speech.valueChanged.connect(self.auto_save)
        self._max_speech = QDoubleSpinBox()
        self._max_speech.setRange(2.0, 30.0)
        self._max_speech.setSingleStep(1.0)
        self._max_speech.setValue(s.get("max_speech_duration", 6.0))
        self._max_speech.setSuffix(" s")
        self._max_speech.valueChanged.connect(self._on_timing_changed)
        self._max_speech.valueChanged.connect(self.auto_save)
        self._silence_mode = QComboBox()
        self._silence_mode.addItems([t("silence_auto"), t("silence_fixed")])
        saved_smode = s.get("silence_mode", "auto")
        self._silence_mode.setCurrentIndex(0 if saved_smode == "auto" else 1)
        self._silence_mode.currentIndexChanged.connect(self._on_silence_mode_changed)
        self._silence_mode.currentIndexChanged.connect(self._on_timing_changed)
        self._silence_mode.currentIndexChanged.connect(self.auto_save)

        self._silence_duration = QDoubleSpinBox()
        self._silence_duration.setRange(0.1, 3.0)
        self._silence_duration.setSingleStep(0.1)
        self._silence_duration.setValue(s.get("silence_duration", 0.8))
        self._silence_duration.setSuffix(" s")
        self._silence_duration.setEnabled(saved_smode != "auto")
        # Disabled in Auto mode: explain why on hover (Qt hides tooltips on
        # disabled widgets unless WA_AlwaysShowToolTips is set).
        self._silence_duration.setToolTip(t("silence_dur_disabled_tooltip"))
        self._silence_duration.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self._silence_duration.valueChanged.connect(self._on_timing_changed)
        self._silence_duration.valueChanged.connect(self.auto_save)

        timing_layout.addWidget(QLabel(t("label_min_speech")), 0, 0)
        timing_layout.addWidget(self._min_speech, 0, 1)
        timing_layout.addWidget(QLabel(t("label_max_speech")), 1, 0)
        timing_layout.addWidget(self._max_speech, 1, 1)
        timing_layout.addWidget(QLabel(t("label_silence")), 2, 0)
        timing_layout.addWidget(self._silence_mode, 2, 1)
        timing_layout.addWidget(QLabel(t("label_silence_dur")), 3, 0)
        timing_layout.addWidget(self._silence_duration, 3, 1)

        self._incremental_asr_cb = QCheckBox(t("label_incremental_asr"))
        self._incremental_asr_cb.setToolTip(t("incremental_asr_tooltip"))
        self._incremental_asr_cb.setChecked(s.get("incremental_asr", False))
        self._incremental_asr_cb.toggled.connect(self._on_timing_changed)
        self._incremental_asr_cb.toggled.connect(self.auto_save)
        timing_layout.addWidget(self._incremental_asr_cb, 4, 0)

        self._interim_interval_spin = QDoubleSpinBox()
        self._interim_interval_spin.setRange(1.0, 10.0)
        self._interim_interval_spin.setSingleStep(0.5)
        self._interim_interval_spin.setValue(s.get("interim_interval", 2.0))
        self._interim_interval_spin.setSuffix(" s")
        self._interim_interval_spin.setEnabled(s.get("incremental_asr", False))
        # Disabled until Incremental ASR is checked: explain why on hover.
        self._interim_interval_spin.setToolTip(t("interim_interval_disabled_tooltip"))
        self._interim_interval_spin.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self._interim_interval_spin.valueChanged.connect(self._on_timing_changed)
        self._interim_interval_spin.valueChanged.connect(self.auto_save)
        self._incremental_asr_cb.toggled.connect(self._on_incremental_toggled)
        timing_layout.addWidget(QLabel(t("label_interim_interval")), 5, 0)
        timing_layout.addWidget(self._interim_interval_spin, 5, 1)

        layout.addWidget(timing_group)

        layout.addStretch()

    def _selected_engine_id(self) -> str:
        return self._ENGINE_IDS[self._asr_engine.currentIndex()]

    def _refresh_engine_status(self) -> None:
        import sys as _sys

        from livetranslate.asr.availability import engine_status
        from livetranslate.asr.registry import ENGINE_REGISTRY
        from livetranslate.core import engine_runtime
        from livetranslate.core.systeminfo import detect_accelerator, detect_variant

        engine_id = self._selected_engine_id()
        spec = ENGINE_REGISTRY.get(engine_id)
        if spec is None:
            return
        status = engine_status(engine_id, _sys.platform)
        active = engine_runtime.active_variant()
        accel = detect_accelerator()
        variant = active or detect_variant()
        hardware = accel.device_name or t("runtime_hardware_cpu")

        # P4: engine_status() probes the GUI import spec, which never sees
        # the engine venv (site-packages are injected only into the ASR
        # worker). A venv-backed engine with an active variant is installed —
        # don't keep reporting needs-extras (which re-fires the install
        # button and loops on "variant already installed").
        if status == "needs-extras" and active:
            status = "available"

        if status == "available":
            text = t("engine_status_available")
        elif status == "not-implemented":
            text = t("engine_status_not_implemented")
        elif status == "needs-extras":
            text = t("engine_status_needs_extras").format(size=spec.download_gb)
        elif status == "needs-model":
            text = t("engine_status_needs_model")
        else:
            text = t("engine_status_unsupported")
        if active:
            text += f"  ·  {t('runtime_variant')}: {active}  ·  {t('runtime_hardware')}: {hardware}"
        elif not getattr(_sys, "frozen", False):
            text += f"  ·  {t('runtime_hardware')}: {hardware}"
        self._engine_status_label.setText(text)

        frozen = bool(getattr(_sys, "frozen", False))
        # Install button: frozen builds need the engine venv (install the
        # recommended variant); dev builds sync uv extras.
        if status == "needs-extras":
            self._engine_install_btn.setEnabled(True)
            self._engine_install_btn.setToolTip("")
            self._engine_install_btn.setText(
                t("runtime_install_variant").format(variant=variant)
                if frozen
                else t("btn_install_engine")
            )
            self._engine_install_btn.show()
        else:
            self._engine_install_btn.hide()
        # Switch/remove: meaningful only when at least one venv exists.
        if frozen and active:
            self._runtime_switch_btn.setEnabled(False)  # single-variant MVP: switching
            self._runtime_switch_btn.setToolTip(t("runtime_switch_hint"))
            self._runtime_switch_btn.show()
            self._runtime_remove_btn.show()
        else:
            self._runtime_switch_btn.hide()
            self._runtime_remove_btn.hide()

    def _on_mirror_changed(self) -> None:
        s = self.settings
        prefs = dict(s.get("engine_runtime") or {})
        prefs["mirror"] = self._runtime_mirror.currentData()
        s["engine_runtime"] = prefs
        self.auto_save()

    def _install_engine_deps(self) -> None:
        import sys as _sys

        if not getattr(_sys, "frozen", False):
            self._install_dev_extras()
            return
        self._install_frozen_variant()

    def _install_dev_extras(self) -> None:
        import shutil
        import subprocess
        import threading

        from livetranslate.asr.availability import EXTRAS_PROBE_MAP, extras_installed
        from livetranslate.asr.registry import ENGINE_REGISTRY
        from livetranslate.core.paths import PROJECT_ROOT

        if shutil.which("uv") is None:
            QMessageBox.warning(self, t("btn_install_engine"), t("engine_install_needs_uv"))
            return
        spec = ENGINE_REGISTRY[self._selected_engine_id()]
        extras = list(spec.extras)
        # uv sync prunes unlisted groups — keep every already-installed extra.
        for other in EXTRAS_PROBE_MAP:
            if other not in extras and extras_installed(EXTRAS_PROBE_MAP[other]):
                extras.append(other)
        cmd = ["uv", "sync"] + [f"--extra={e}" for e in extras]
        self._install_ok = False
        self._engine_install_btn.setEnabled(False)
        self._engine_install_btn.setText(t("engine_installing"))

        def _run() -> None:
            # uv emits UTF-8; locale decoding (GBK) can crash the reader
            # thread and leave stderr None — decode as UTF-8 with replacement.
            proc = subprocess.run(
                cmd, cwd=str(PROJECT_ROOT), capture_output=True, encoding="utf-8", errors="replace"
            )
            self._install_ok = proc.returncode == 0
            self._install_tail = (proc.stderr or "")[-400:]
            self.engine_install_finished.emit()

        threading.Thread(target=_run, daemon=True).start()

    def _install_frozen_variant(self) -> None:
        import threading

        from livetranslate.core.systeminfo import detect_variant
        from livetranslate.core.uv_runner import install_variant

        variant = detect_variant()
        prefs = self.settings.get("engine_runtime") or {}
        mirror = prefs.get("mirror", "auto")
        self._install_ok = False
        self._install_tail = ""
        self._engine_install_btn.setEnabled(False)
        self._engine_install_btn.setText(t("engine_installing"))

        def _progress(message: str) -> None:
            self.runtime_progress.emit(message)

        def _run() -> None:
            from livetranslate.core.version import app_version

            try:
                install_variant(
                    variant,
                    app_version=app_version(),
                    pypi_mirror=mirror,
                    progress_cb=_progress,
                )
                self._install_ok = True
            except Exception as exc:  # UvRunnerError and friends → visible retry
                self._install_ok = False
                self._install_tail = str(exc)
            self.engine_install_finished.emit()

        threading.Thread(target=_run, daemon=True).start()

    def _switch_variant(self) -> None:
        from livetranslate.core import engine_runtime

        variants = engine_runtime.installed_variants()
        if len(variants) < 2:
            QMessageBox.information(self, t("runtime_btn_switch"), t("runtime_switch_hint"))
            return
        current = engine_runtime.active_variant()
        target = next((v for v in variants if v != current), None)
        if target:
            engine_runtime.activate(target)
            self._refresh_engine_status()
            QMessageBox.information(self, t("runtime_btn_switch"), t("runtime_restart_hint"))

    def _remove_variant(self) -> None:
        from livetranslate.core import engine_runtime

        active = engine_runtime.active_variant()
        if not active:
            return
        answer = QMessageBox.question(
            self,
            t("runtime_btn_remove"),
            t("runtime_remove_confirm").format(variant=active),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        engine_runtime.remove_variant(active)
        self._refresh_engine_status()

    @pyqtSlot()
    def _on_engine_install_finished(self) -> None:
        self._engine_install_btn.setText(t("btn_install_engine"))
        self._refresh_engine_status()
        if not self._install_ok:
            QMessageBox.warning(
                self,
                t("btn_install_engine"),
                t("engine_install_failed") + chr(10) + str(getattr(self, "_install_tail", "")),
            )

    def collect(self):
        """Write this tab's widget state into the shared settings dict."""
        self.settings["asr_language"] = self.get_asr_lang_code()
        engine_map = {
            0: "whisper",
            1: "funasr",
            2: "anime-whisper",
            3: "remote-whisper",
        }
        self.settings["asr_engine"] = engine_map.get(self._asr_engine.currentIndex(), "whisper")
        self.settings["funasr_model"] = self._selected_funasr_model()
        url = self._remote_url_edit.text().strip()
        if url:
            self.settings["remote_asr_url"] = url
        self.settings["remote_asr_token"] = self._remote_token_edit.text().strip()
        self.settings["whisper_model_size"] = self._selected_whisper_model()
        dev_text = self._asr_device.currentText()
        self.settings["asr_device"] = dev_text.split(" (")[0]
        audio_idx = self._audio_device.currentIndex()
        if audio_idx == 0:
            self.settings["audio_device"] = "__disabled__"
        elif audio_idx == 1:
            self.settings["audio_device"] = None
        else:
            self.settings["audio_device"] = self._audio_device.currentText()
        mic_idx = self._mic_device.currentIndex()
        if mic_idx == 0:
            self.settings["mic_device"] = None
        elif mic_idx == 1:
            self.settings["mic_device"] = "__default__"
        else:
            self.settings["mic_device"] = self._mic_device.currentText()
        self.settings["hub"] = "ms" if self._hub_combo.currentIndex() == 0 else "hf"
        self.settings["sensevoice_pad_seconds"] = round(self._sensevoice_pad_seconds.value(), 2)
        self.settings["whisper_pad_seconds"] = round(self._whisper_pad_seconds.value(), 2)
        self._on_timing_changed()

    def get_asr_lang_code(self) -> str:
        """Get the language code from the ASR language combo (stored as userData)."""
        return self._asr_lang.currentData() or "auto"

    def sync_asr_language(self, code: str):
        """Sync the combo with a language code coming from outside the panel."""
        idx = self._asr_lang.findData(code)
        if idx >= 0:
            self._asr_lang.blockSignals(True)
            self._asr_lang.setCurrentIndex(idx)
            self._asr_lang.blockSignals(False)

    def _on_asr_lang_combo_changed(self, _index):
        self.panel.asr_language_changed.emit(self._asr_lang.currentData() or "auto")

    def _on_engine_changed_whisper_vis(self, index):
        self._whisper_group.setVisible(index == 0)
        is_funasr = index == 1
        if hasattr(self, "_funasr_model_combo"):
            self._funasr_model_label.setVisible(is_funasr)
            self._funasr_model_combo.setVisible(is_funasr)
        if hasattr(self, "_whisper_pad_seconds"):
            is_whisper = index == 0
            self._whisper_pad_label.setVisible(is_whisper)
            self._whisper_pad_seconds.setVisible(is_whisper)
        if hasattr(self, "_sensevoice_pad_seconds"):
            show_funasr_pad = is_funasr and funasr_supports_padding(self._selected_funasr_model())
            self._sensevoice_pad_label.setVisible(show_funasr_pad)
            self._sensevoice_pad_seconds.setVisible(show_funasr_pad)
        if hasattr(self, "_remote_group"):
            self._remote_group.setVisible(index == 3)

    def _selected_funasr_model(self) -> str:
        value = self._funasr_model_combo.currentData()
        return normalize_funasr_model_key(str(value) if value else None)

    def _on_funasr_model_changed(self):
        self.settings["funasr_model"] = self._selected_funasr_model()
        self._on_engine_changed_whisper_vis(self._asr_engine.currentIndex())
        self.auto_save()

    def _selected_whisper_model(self) -> str:
        value = self._whisper_size_combo.currentData()
        return str(value) if value else self._whisper_size_combo.currentText()

    def _populate_whisper_models(self, saved_value: str):
        self._whisper_size_combo.clear()
        for size in WHISPER_SIZES:
            self._whisper_size_combo.addItem(size, size)

        local_prefix = t("whisper_local_prefix")
        for item in list_local_faster_whisper_models():
            idx = self._whisper_size_combo.count()
            self._whisper_size_combo.addItem(f"{local_prefix}: {item['name']}", item["path"])
            self._whisper_size_combo.setItemData(idx, item["path"], Qt.ItemDataRole.ToolTipRole)

        selected = resolve_custom_whisper_model(saved_value) or saved_value
        idx = self._whisper_size_combo.findData(selected)
        if idx < 0:
            idx = self._whisper_size_combo.findText(saved_value)
        if idx < 0 and selected:
            label = f"{t('whisper_missing_local')}: {Path(str(selected)).name}"
            idx = self._whisper_size_combo.count()
            self._whisper_size_combo.addItem(label, selected)
            self._whisper_size_combo.setItemData(idx, str(selected), Qt.ItemDataRole.ToolTipRole)
        if idx >= 0:
            self._whisper_size_combo.setCurrentIndex(idx)

    def _set_whisper_status(self, text: str, kind: str) -> None:
        """Status text with a theme-aware color (see _chrome QSS rules)."""
        self._whisper_status.setText(text)
        self._whisper_status.setProperty("status", kind)
        style = self._whisper_status.style()
        style.unpolish(self._whisper_status)
        style.polish(self._whisper_status)

    def _update_whisper_size_label(self):
        from livetranslate.modeling.manager import is_asr_cached
        from livetranslate.modeling.registry import MODEL_SIZE_BYTES

        size = self._selected_whisper_model()
        cached = is_asr_cached("whisper", size, self.settings.get("hub", "ms"))
        if size not in WHISPER_SIZES:
            if cached:
                self._set_whisper_status(t("whisper_local_ready"), "ok")
            else:
                self._set_whisper_status(t("whisper_invalid_local"), "error")
            self._whisper_dl_btn.setEnabled(False)
            return
        if cached:
            self._set_whisper_status(t("whisper_already_cached"), "ok")
            self._whisper_dl_btn.setEnabled(False)
        else:
            est = MODEL_SIZE_BYTES.get(f"whisper-{size}", 0)
            self._set_whisper_status(f"~{format_size(est)}", "none")
            self._whisper_dl_btn.setEnabled(True)

    def _on_whisper_size_changed(self):
        self.settings["whisper_model_size"] = self._selected_whisper_model()
        self._update_whisper_size_label()
        # If already cached, switch engine immediately
        from livetranslate.modeling.manager import is_asr_cached

        size = self._selected_whisper_model()
        if is_asr_cached("whisper", size, self.settings.get("hub", "ms")):
            self.auto_save()

    def _download_whisper(self):
        from livetranslate.modeling.manager import get_missing_models, is_asr_cached

        size = self._selected_whisper_model()
        if size not in WHISPER_SIZES:
            return
        hub = self.settings.get("hub", "ms")
        if is_asr_cached("whisper", size, hub):
            return
        missing = get_missing_models("whisper", size, hub)
        missing = [m for m in missing if m["type"] != "silero-vad"]
        if not missing:
            return
        from livetranslate.ui.dialogs import ModelDownloadDialog

        dlg = ModelDownloadDialog(missing, hub=hub, parent=self.panel)
        if dlg.exec() == dlg.DialogCode.Accepted:
            self._update_whisper_size_label()
            # Switch to Whisper engine with the downloaded size
            self.auto_save()

    # ── VAD / timing slots ──

    def _on_silence_mode_changed(self, index):
        self._silence_duration.setEnabled(index == 1)
        # Auto mode: keep the "why disabled" tooltip; Fixed mode: clear it.
        self._silence_duration.setToolTip("" if index == 1 else t("silence_dur_disabled_tooltip"))

    def _on_incremental_toggled(self, checked):
        self._interim_interval_spin.setEnabled(checked)
        self._interim_interval_spin.setToolTip(
            "" if checked else t("interim_interval_disabled_tooltip")
        )

    def _on_vad_mode_changed(self, index):
        modes = ["silero", "energy", "disabled"]
        self.settings["vad_mode"] = modes[index]

    def _on_threshold_changed(self, value):
        val = value / 100.0
        self.settings["vad_threshold"] = val
        self._vad_threshold_label.setText(f"{value}%")
        if not self._vad_threshold_slider.isSliderDown():
            self.auto_save()

    def _on_energy_changed(self, value):
        val = value / 1000.0
        self.settings["energy_threshold"] = val
        self._energy_label.setText(f"{value}\u2030")
        if not self._energy_slider.isSliderDown():
            self.auto_save()

    def _on_timing_changed(self):
        self.settings["min_speech_duration"] = round(self._min_speech.value(), 2)
        self.settings["max_speech_duration"] = round(self._max_speech.value(), 2)
        self.settings["silence_mode"] = (
            "auto" if self._silence_mode.currentIndex() == 0 else "fixed"
        )
        self.settings["silence_duration"] = round(self._silence_duration.value(), 2)
        self.settings["incremental_asr"] = self._incremental_asr_cb.isChecked()
        self.settings["interim_interval"] = round(self._interim_interval_spin.value(), 2)
