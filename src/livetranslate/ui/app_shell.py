"""App shell: tray menu, hotkeys and cross-window wiring.

Moved out of main() so the entrypoint only performs startup sequencing
(setup wizard, model download, window creation) and delegates all the
interactive wiring to build_tray_shell().
"""

import logging
import sys
import types

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QActionGroup, QCursor
from PyQt6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from livetranslate.core.i18n import COMMON_LANG_CODES, LANGUAGES, t
from livetranslate.platform.window import wayland_positioning_supported
from livetranslate.ui.hotkeys import DEFAULT_HOTKEYS, HotkeyManager
from livetranslate.ui.icons import create_app_icon

log = logging.getLogger("LiveTranslate.Shell")


def build_tray_shell(
    app,
    live_trans,
    overlay,
    subwin,
    panel,
    tray,
    log_window,
    subwin_was_enabled,
):
    """Wire the tray menu, hotkeys and the overlay/subtitle/panel sync.

    Returns a namespace with on_start / on_quit callbacks.
    """
    menu = QMenu()

    # --- Status line (read-only, refreshed on every menu open) ---
    # Every QAction is parented to its menu: PyQt garbage-collects
    # parent-less QActions once the shell's local references go away,
    # which silently removed menu entries at runtime.
    status_action = QAction("", menu)
    status_action.setEnabled(False)
    menu.addAction(status_action)
    menu.addSeparator()

    # --- Pause / Resume toggle ---
    pause_action = QAction(t("tray_pause"), menu)
    _is_running = [True]  # mutable for closure

    def on_start():
        try:
            live_trans.start()
            overlay.set_running(True)
            _is_running[0] = True
            pause_action.setText(t("tray_pause"))
            tray.setIcon(create_app_icon("run"))
        except Exception as e:
            log.error(f"Start error: {e}", exc_info=True)

    def on_pause():
        live_trans.pause()
        overlay.set_running(False)
        _is_running[0] = False
        pause_action.setText(t("tray_resume"))
        tray.setIcon(create_app_icon("pause"))

    def on_resume():
        live_trans.resume()
        overlay.set_running(True)
        _is_running[0] = True
        pause_action.setText(t("tray_pause"))
        tray.setIcon(create_app_icon("run"))

    def on_toggle_pause():
        if _is_running[0]:
            on_pause()
        else:
            on_resume()

    pause_action.triggered.connect(on_toggle_pause)
    menu.addAction(pause_action)

    # --- Clear subtitles ---
    clear_action = QAction(t("tray_clear_subtitles"), menu)
    clear_action.triggered.connect(lambda _checked: overlay.clear())
    menu.addAction(clear_action)
    menu.addSeparator()

    # --- Show/hide overlay ---
    overlay_toggle_action = QAction(t("tray_hide_overlay"), menu)

    _hide_notified = [False]

    def on_toggle_overlay():
        if overlay.isVisible():
            overlay.hide()
            overlay_toggle_action.setText(t("tray_show_overlay"))
            if not _hide_notified[0]:
                _hide_notified[0] = True
                tray.showMessage(
                    "LiveTranslate",
                    t("hide_tray_hint"),
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
        else:
            overlay.show()
            overlay.raise_()
            overlay_toggle_action.setText(t("tray_hide_overlay"))

    overlay_toggle_action.triggered.connect(on_toggle_overlay)
    menu.addAction(overlay_toggle_action)

    # --- Subtitle window toggle ---
    def _save_overlay_pos():
        if not wayland_positioning_supported():
            return  # §3.7: Wayland ignores move(); nothing to persist
        pos = overlay.pos()
        size = overlay.size()
        panel.update_settings(
            {
                "overlay_x": pos.x(),
                "overlay_y": pos.y(),
                "overlay_w": size.width(),
                "overlay_h": size.height(),
            }
        )

    overlay.position_changed.connect(_save_overlay_pos)

    subwin_toggle_action = QAction(t("subwin_show"), menu)
    subwin_toggle_action.setCheckable(True)

    def _save_subwin_state():
        sm = dict(panel.get_settings().get("subtitle_mode") or {})
        sm["enabled"] = subwin.isVisible()
        if wayland_positioning_supported():
            pos = subwin.pos()
            sm["window_x"] = pos.x()
            sm["window_y"] = pos.y()
        panel.update_settings({"subtitle_mode": sm})

    _subwin_notified = [False]

    def on_toggle_subwin(checked):
        if checked:
            subwin.show()
            subwin.raise_()
            if not _subwin_notified[0]:
                _subwin_notified[0] = True
                tray.showMessage(
                    "LiveTranslate",
                    t("subwin_drag_hint"),
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
        else:
            subwin.hide()
        overlay.set_subtitle_checked(checked)
        _save_subwin_state()

    subwin_toggle_action.toggled.connect(on_toggle_subwin)
    subwin.position_changed.connect(_save_subwin_state)

    # Sync when subtitle window is manually closed (e.g. Alt+F4)
    def _on_subwin_closed():
        subwin_toggle_action.blockSignals(True)
        subwin_toggle_action.setChecked(False)
        subwin_toggle_action.blockSignals(False)
        overlay.set_subtitle_checked(False)
        _save_subwin_state()

    subwin.window_closed.connect(_on_subwin_closed)

    # Restore subtitle window visibility from saved state
    if subwin_was_enabled:
        subwin_toggle_action.setChecked(True)

    menu.addAction(subwin_toggle_action)

    # Quick toggle for subtitle-window click-through (mirrors the settings checkbox).
    subwin_ct_action = QAction(t("subwin_click_through_tray"), menu)
    subwin_ct_action.setCheckable(True)
    _subwin_init = panel.get_settings().get("subtitle_mode") or {}
    subwin_ct_action.setChecked(bool(_subwin_init.get("click_through", False)))

    def on_toggle_subwin_ct(checked):
        subwin.set_click_through(checked)
        panel.set_subtitle_click_through(checked)

    subwin_ct_action.toggled.connect(on_toggle_subwin_ct)
    menu.addAction(subwin_ct_action)

    # Connect overlay subtitle button
    def _on_overlay_subtitle_toggle():
        subwin_toggle_action.setChecked(not subwin_toggle_action.isChecked())

    overlay.subtitle_toggled.connect(_on_overlay_subtitle_toggle)

    # Connect panel subtitle settings changes
    def _on_panel_subtitle_changed(s):
        subwin.apply_settings(s)
        subwin_ct_action.blockSignals(True)
        subwin_ct_action.setChecked(bool(s.get("click_through", False)))
        subwin_ct_action.blockSignals(False)

    panel.subtitle_settings_changed.connect(_on_panel_subtitle_changed)

    def _on_reset_positions():
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry()
        subwin.move(100, 100)
        _save_subwin_state()
        ow, oh = overlay.width(), overlay.height()
        overlay.move(geo.right() - ow - 50, geo.bottom() - oh - 100)
        _save_overlay_pos()

    panel.reset_positions.connect(_on_reset_positions)

    menu.addSeparator()

    # --- Show log / panel ---
    log_action = QAction(t("tray_show_log"), menu)
    panel_action = QAction(t("tray_show_panel"), menu)

    def on_toggle_log():
        if log_window.isVisible():
            log_window.hide()
        else:
            log_window.show()
            log_window.raise_()

    def on_toggle_panel():
        if panel.isVisible():
            panel.hide()
        else:
            panel.show()
            panel.raise_()

    def on_open_diagnostics():
        from livetranslate.ui.diagnostics import DiagnosticsDialog

        dlg = DiagnosticsDialog(live_trans)
        dlg.exec()

    diag_action = QAction(t("tray_diagnostics"), menu)
    diag_action.triggered.connect(on_open_diagnostics)

    log_action.triggered.connect(on_toggle_log)
    panel_action.triggered.connect(on_toggle_panel)

    # --- Overlay submenu (click-through, topmost, auto-scroll, taskbar) ---
    overlay_menu = QMenu(t("tray_menu_overlay"), menu)

    ct_action = QAction(t("click_through"), overlay_menu)
    topmost_action = QAction(t("top_most"), overlay_menu)
    autoscroll_action = QAction(t("auto_scroll"), overlay_menu)
    taskbar_action = QAction(t("taskbar"), overlay_menu)
    for _a in (ct_action, topmost_action, autoscroll_action, taskbar_action):
        _a.setCheckable(True)
    topmost_action.setChecked(True)
    autoscroll_action.setChecked(True)

    # Tray → overlay sync
    ct_action.toggled.connect(overlay.set_click_through_checked)
    topmost_action.toggled.connect(overlay.set_topmost_checked)
    autoscroll_action.toggled.connect(overlay.set_auto_scroll_checked)
    taskbar_action.toggled.connect(overlay.set_taskbar_checked)

    # Overlay → tray sync
    overlay.click_through_toggled.connect(lambda v: ct_action.setChecked(v))
    overlay.topmost_toggled.connect(lambda v: topmost_action.setChecked(v))
    overlay.auto_scroll_toggled.connect(lambda v: autoscroll_action.setChecked(v))
    overlay.taskbar_toggled.connect(lambda v: taskbar_action.setChecked(v))

    overlay_menu.addAction(ct_action)
    overlay_menu.addAction(topmost_action)
    overlay_menu.addAction(autoscroll_action)
    overlay_menu.addAction(taskbar_action)

    # --- Model submenu ---
    model_menu = QMenu(t("tray_menu_model"), menu)
    model_action_group = QActionGroup(model_menu)
    model_action_group.setExclusive(True)

    def _rebuild_model_menu():
        for a in model_action_group.actions():
            model_action_group.removeAction(a)
        model_menu.clear()
        settings = panel.get_settings()
        models = settings.get("models", [])
        active = settings.get("active_model", 0)
        for i, m in enumerate(models):
            name = m.get("name", m.get("model", "?"))
            action = QAction(name, model_menu)
            action.setCheckable(True)
            if i == active:
                action.setChecked(True)
            model_action_group.addAction(action)
            action.triggered.connect(lambda checked, idx=i: _on_tray_model_switch(idx))
            model_menu.addAction(action)

    def _on_tray_model_switch(index):
        models = panel.get_settings().get("models", [])
        if 0 <= index < len(models):
            panel.update_settings({"active_model": index})
            panel.refresh_model_list()
            live_trans.on_model_changed(models[index])
            overlay.set_models(models, index)

    def on_overlay_model_switch(index):
        models = panel.get_settings().get("models", [])
        if 0 <= index < len(models):
            panel.update_settings({"active_model": index})
            panel.refresh_model_list()
            live_trans.on_model_changed(models[index])
        _rebuild_model_menu()

    model_menu.aboutToShow.connect(_rebuild_model_menu)
    menu.addMenu(model_menu)

    # --- Target language submenu ---
    lang_menu = QMenu(t("tray_menu_target_lang"), menu)
    lang_action_group = QActionGroup(lang_menu)
    lang_action_group.setExclusive(True)
    _lang_actions = {}
    lang_more_menu = QMenu(t("tray_more_langs"), lang_menu)

    for code, native in LANGUAGES:
        if code == "auto":
            continue
        owner = lang_menu if code in COMMON_LANG_CODES else lang_more_menu
        action = QAction(f"{code} - {native}", owner)
        action.setCheckable(True)
        lang_action_group.addAction(action)
        action.triggered.connect(lambda checked, lc=code: _on_tray_lang_switch(lc))
        owner.addAction(action)
        _lang_actions[code] = action

    lang_menu.addMenu(lang_more_menu)

    current_target = panel.get_settings().get("target_language", "zh")
    if current_target in _lang_actions:
        _lang_actions[current_target].setChecked(True)

    def _on_tray_lang_switch(lang_code):
        overlay.set_target_language(lang_code)
        live_trans.on_target_language_changed(lang_code)
        panel.update_settings({"target_language": lang_code})

    # Overlay → tray lang sync
    def _on_overlay_lang_changed(lang_code):
        if lang_code in _lang_actions:
            _lang_actions[lang_code].setChecked(True)

    overlay.target_language_changed.connect(_on_overlay_lang_changed)

    menu.addMenu(lang_menu)

    # --- ASR language hint submenu ---
    asr_lang_menu = QMenu(t("tray_menu_asr_lang"), menu)
    asr_lang_action_group = QActionGroup(asr_lang_menu)
    asr_lang_action_group.setExclusive(True)
    _asr_lang_actions = {}
    asr_more_menu = QMenu(t("tray_more_langs"), asr_lang_menu)

    for code, native in LANGUAGES:
        label = t("asr_lang_auto") if code == "auto" else native
        owner = asr_lang_menu if code in COMMON_LANG_CODES else asr_more_menu
        action = QAction(f"{code} - {label}", owner)
        action.setCheckable(True)
        asr_lang_action_group.addAction(action)
        action.triggered.connect(lambda checked, c=code: _on_tray_asr_lang(c))
        owner.addAction(action)
        _asr_lang_actions[code] = action

    asr_lang_menu.addMenu(asr_more_menu)

    current_asr_lang = panel.get_settings().get("asr_language", "auto")
    if current_asr_lang in _asr_lang_actions:
        _asr_lang_actions[current_asr_lang].setChecked(True)

    def _on_tray_asr_lang(code):
        live_trans.asr_controller.set_language(code)
        panel.set_asr_language(code)

    menu.addMenu(asr_lang_menu)
    menu.addSeparator()

    # --- Overlay modes (mirrors the overlay header checkboxes) ---
    menu.addMenu(overlay_menu)
    menu.addSeparator()

    # --- Tools ---
    menu.addAction(panel_action)
    menu.addAction(log_action)
    menu.addAction(diag_action)
    menu.addSeparator()

    # --- Export submenu ---
    export_menu = QMenu(t("export_menu"), menu)
    export_orig_action = QAction(t("export_original"), export_menu)
    export_trans_action = QAction(t("export_translation"), export_menu)
    export_all_action = QAction(t("export_all"), export_menu)
    export_orig_action.triggered.connect(lambda: overlay.export_messages("original", parent=panel))
    export_trans_action.triggered.connect(
        lambda: overlay.export_messages("translation", parent=panel)
    )
    export_all_action.triggered.connect(lambda: overlay.export_messages("both", parent=panel))
    export_menu.addAction(export_orig_action)
    export_menu.addAction(export_trans_action)
    export_menu.addAction(export_all_action)
    menu.addMenu(export_menu)
    menu.addSeparator()

    # --- Status line + tray tooltip, refreshed on every menu open ---
    def _refresh_status():
        settings = panel.get_settings()
        model = panel.get_active_model()
        model_name = (model or {}).get("name") or "?"
        engine = getattr(getattr(live_trans, "_asr_ctl", None), "type", "?") or "?"
        src = settings.get("asr_language", "auto")
        tgt = settings.get("target_language", "zh")
        state = t("tray_state_running") if _is_running[0] else t("tray_state_paused")
        text = t("tray_status_format").format(
            state=state, engine=engine, model=model_name, src=src, tgt=tgt
        )
        status_action.setText(text)
        tray.setToolTip(f"LiveTranslate — {text}")

    menu.aboutToShow.connect(_refresh_status)

    # --- Quit + hotkeys ---
    quit_action = QAction(t("quit"), menu)

    hotkeys = HotkeyManager()
    _active_hotkeys = [dict(DEFAULT_HOTKEYS)]

    def _apply_hotkeys(combos: dict, interactive: bool = False) -> None:
        # Re-register from scratch. OS conflicts revert to the last-good
        # combo; user-initiated changes surface the §3.6 conflict copy.
        for name in list(hotkeys._combos):
            hotkeys.unregister(name)
        applied: dict[str, str] = {}
        failed: list[str] = []
        for name in DEFAULT_HOTKEYS:
            combo = combos.get(name, DEFAULT_HOTKEYS[name])
            status = hotkeys.register(name, combo)
            if status.ok:
                applied[name] = combo
            else:
                failed.append(name)
                fallback = _active_hotkeys[0].get(name, DEFAULT_HOTKEYS[name])
                hotkeys.register(name, fallback)
                applied[name] = fallback
        _active_hotkeys[0] = applied
        if failed:
            if interactive:
                name = failed[0]
                tray.showMessage(
                    "LiveTranslate",
                    t("err_hotkey_conflict").format(combo=combos.get(name, "")),
                    QSystemTrayIcon.MessageIcon.Warning,
                    6000,
                )
                panel.set_hotkey_combo(name, applied[name])
            log.warning(f"Hotkey registration failed for {failed} — kept fallbacks")

    def _on_hotkey(name):
        if name == "pause":
            on_toggle_pause()
        elif name == "overlay":
            on_toggle_overlay()
        elif name == "subtitle":
            subwin_toggle_action.setChecked(not subwin_toggle_action.isChecked())
        elif name == "clear":
            overlay.clear()

    hotkeys.triggered.connect(_on_hotkey)
    panel.hotkeys_changed.connect(lambda c: _apply_hotkeys(c, interactive=True))
    QTimer.singleShot(
        500, lambda: _apply_hotkeys(panel.get_settings().get("hotkeys") or dict(DEFAULT_HOTKEYS))
    )

    def on_quit(confirm: bool = True):
        """Quit the app; programmatic exits (smoke, SIGINT) skip the
        confirmation dialog."""
        if confirm:
            ret = QMessageBox.question(
                panel,
                t("quit_confirm_title"),
                t("quit_confirm_msg"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ret != QMessageBox.StandardButton.Yes:
                return
        hotkeys.stop()
        live_trans.stop()
        app.quit()

    quit_action.triggered.connect(on_quit)
    menu.addAction(quit_action)

    # --- Connect overlay signals ---
    overlay.settings_requested.connect(on_toggle_panel)
    # §3.5.6: the error banner routes straight to the diagnostics cards.
    overlay.error_banner_clicked.connect(on_open_diagnostics)
    # Translation/engine errors flip the tray icon to the error variant;
    # start/pause/resume restore run/pause below.
    overlay.error_banner_signal.connect(lambda _msg: tray.setIcon(create_app_icon("error")))
    overlay.target_language_changed.connect(live_trans.on_target_language_changed)

    def _on_overlay_source_lang(code):
        """Overlay source language combo → sync to panel + ASR engine + tray."""
        _on_tray_asr_lang(code)
        overlay.set_source_language(code)

    def _on_panel_asr_lang_changed(code):
        """Panel ASR language combo → sync to overlay."""
        overlay.set_source_language(code)

    overlay.source_language_changed.connect(_on_overlay_source_lang)
    panel.asr_language_changed.connect(_on_panel_asr_lang_changed)
    overlay.model_switch_requested.connect(on_overlay_model_switch)
    overlay.start_requested.connect(on_resume)
    overlay.stop_requested.connect(on_pause)
    overlay.hide_requested.connect(on_toggle_overlay)
    overlay.quit_requested.connect(on_quit)

    def _show_overlay():
        """Left-click on the tray: bring up the main overlay window."""
        if not overlay.isVisible():
            overlay.show()
            overlay_toggle_action.setText(t("tray_hide_overlay"))
        overlay.raise_()

    def _on_tray_activated(reason):
        if reason == QSystemTrayIcon.ActivationReason.Context:
            menu.popup(QCursor.pos())
        elif reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            _show_overlay()

    if sys.platform == "darwin":
        # macOS: the native status-bar menu is the platform convention and
        # follows the system appearance; Qt cannot theme it either way.
        tray.setContextMenu(menu)
    else:
        # Windows/Linux: pop the QSS-themed QMenu ourselves — the native
        # tray menu can never match the app theme. Left click opens the
        # overlay, right click opens the menu.
        tray.activated.connect(_on_tray_activated)

    # -- empty-state guide (plan §3.5.6): periodic re-evaluation --
    _idle_shown = [False]

    def _refresh_empty_guide():
        if overlay.message_count() > 0:
            _idle_shown[0] = False
            overlay.hide_empty_guide()
            return
        settings = live_trans.get_settings() if hasattr(live_trans, "get_settings") else {}
        if not settings.get("models"):
            overlay.show_empty_guide("translation")
        elif getattr(getattr(live_trans, "_pipeline", None), "running", False):
            overlay.show_empty_guide("no-audio")
        elif not _idle_shown[0]:
            _idle_shown[0] = True
            overlay.show_empty_guide("idle")

    def _on_guide_activated(kind: str):
        if kind == "translation":
            on_toggle_panel()
        elif kind == "diagnostics":
            on_open_diagnostics()

    overlay.empty_guide_activated.connect(_on_guide_activated)

    # §3.7 GNOME 无托盘: degrade loudly once (startup banner); the overlay
    # buttons and hotkeys remain the fallback controls.
    if not QSystemTrayIcon.isSystemTrayAvailable():
        log.warning("No system tray available on this desktop")
        QTimer.singleShot(3000, lambda: overlay.show_info(t("err_gnome_tray")))

    empty_state_timer = QTimer()
    empty_state_timer.setInterval(10000)
    empty_state_timer.timeout.connect(_refresh_empty_guide)
    empty_state_timer.start()
    QTimer.singleShot(2000, _refresh_empty_guide)

    def _on_memory_warning(rss_mb: float):
        # Plan §3.2: memory warnings are downgraded from tray popups to a
        # log line + the diagnostics page (a video viewer must never be
        # interrupted mid-watch).
        log.warning(
            "High memory usage: %.0f MB RSS — see the Diagnostics page for details",
            rss_mb,
        )

    live_trans.set_memory_warning_callback(_on_memory_warning)

    return types.SimpleNamespace(on_start=on_start, on_quit=on_quit, menu=menu)
