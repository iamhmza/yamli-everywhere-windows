"""
Yamli Everywhere - Main Application Coordinator.
Integrates the transliteration engine, global keyboard hook, floating overlay,
accessible Clavier Arabe window, settings modal, and system tray icon.
"""

import sys
import os
import tkinter as tk
import winsound
import threading
from pathlib import Path

from config import config, APP_VERSION, APP_NAME

__version__ = APP_VERSION
from engine import YamliEngine
from ui_overlay import CandidateOverlay, HudToast
from ui_clavier import ClavierArabeWindow
from ui_settings import SettingsDialog
from hook_manager import HookManager
from ui_tray import TrayManager

class YamliApplication:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()  # Main root is hidden, acts as event manager

        # 1. Initialize Transliteration Engine
        self.engine = YamliEngine()

        # 2. Initialize UI Overlays
        self.current_theme = config.get("theme", "dark")
        self.overlay = CandidateOverlay(self.root, theme=self.current_theme)
        self.toast = HudToast(self.root)

        # 3. Initialize Settings Dialog
        self.settings_dialog = SettingsDialog(self.root, on_settings_saved=self._on_settings_saved)

        # 4. Initialize Clavier Arabe Window
        self.clavier = ClavierArabeWindow(
            self.root,
            self.engine,
            on_open_settings_callback=self._open_settings_safe,
            on_theme_changed_callback=self._on_theme_changed
        )

        # 5. Initialize Global Keyboard Hook
        self.hook = HookManager(
            engine=self.engine,
            overlay=self.overlay,
            toast=self.toast,
            on_toggle_callback=self._on_hook_toggled,
            on_clavier_open_callback=self._open_clavier_safe,
            clavier_window_getter=self.clavier.get_hwnd
        )

        # 6. Initialize System Tray Manager
        self.tray = TrayManager(
            on_toggle_active=self._on_tray_toggle,
            on_open_clavier=self._open_clavier_safe,
            on_open_settings=self._open_settings_safe,
            on_toggle_theme=self._toggle_theme,
            on_quit=self.quit
        )

    def start(self):
        # Start keyboard hook
        self.hook.start()

        # Start system tray
        self.tray.start()

        toggle_hotkey_name = config.get("toggle_hotkey", "Ctrl+Space")
        clavier_hotkey_name = config.get("clavier_hotkey", "Alt+Y")

        # Show initial startup notification (silent, clean launch)
        self.root.after(
            400,
            lambda: self.toast.show(
                f"🟢 Yamli Ready v{APP_VERSION}! ({toggle_hotkey_name}: Toggle  •  {clavier_hotkey_name}: Clavier)",
                is_active=True
            )
        )

        # Enter main Tkinter loop
        self.root.mainloop()

    def _play_toggle_chime(self, is_active: bool):
        def _beep():
            try:
                # Standard subtle Windows notification beep (no voice files)
                winsound.MessageBeep(winsound.MB_OK if is_active else winsound.MB_ICONASTERISK)
            except Exception:
                pass
        threading.Thread(target=_beep, daemon=True).start()

    def _on_hook_toggled(self, is_active: bool):
        self.tray.set_active(is_active)
        if config.get("sound_feedback", True):
            self._play_toggle_chime(is_active)

    def _on_tray_toggle(self, is_active: bool):
        self.hook.toggle(explicit_state=is_active)

    def _open_clavier_safe(self):
        self.root.after(0, self.clavier.show)

    def _open_settings_safe(self):
        self.root.after(0, self.settings_dialog.show)

    def _on_settings_saved(self):
        self.tray.update_menu()
        self.clavier.apply_theme()
        self.overlay.set_theme(config.get("theme", "dark"))
        toggle_hotkey = config.get("toggle_hotkey", "Ctrl+Space")
        self.toast.show(f"✓ Settings Updated! ({toggle_hotkey})", is_active=True)

    def _toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        config.set("theme", self.current_theme)
        self.root.after(0, lambda: self.overlay.set_theme(self.current_theme))
        self.root.after(0, self.clavier.apply_theme)
        self.root.after(0, self.settings_dialog.apply_theme)

    def _on_theme_changed(self, theme: str):
        self.current_theme = theme
        self.root.after(0, lambda: self.overlay.set_theme(theme))
        self.root.after(0, self.settings_dialog.apply_theme)

    def quit(self):
        self.hook.stop()
        self.tray.stop()
        self.root.after(0, self.root.destroy)
        sys.exit(0)

def main():
    app = YamliApplication()
    app.start()

if __name__ == "__main__":
    main()
