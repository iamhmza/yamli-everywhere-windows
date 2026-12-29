"""
Configuration manager for Yamli Everywhere.
Handles persistent settings (hotkeys, sound, themes, font sizes, providers).
"""

import json
import os
import tempfile
import threading
from pathlib import Path

from logging_utils import get_logger

_logger = get_logger("config")

APP_NAME = "Yamli Everywhere"
APP_VERSION = "0.2.1"

CONFIG_FILE = Path(os.environ.get("APPDATA", str(Path.home()))) / "YamliEverywhere" / "config.json"

DEFAULT_EXCLUDED_PROCESSES = [
    "1password.exe",
    "keepass.exe",
    "keepassxc.exe",
    "bitwarden.exe",
    "lastpass.exe",
    "enpass.exe",
    "dashlane.exe",
    "credentialuibroker.exe",
]

DEFAULT_CONFIG = {
    "enabled_by_default": True,
    "toggle_hotkey": "Ctrl+Space",  # "Ctrl+Space" | "Alt+Shift" | "Ctrl+Shift" | "F8" | "F9" | "F12" | "CapsLock"
    "clavier_hotkey": "Alt+Y",       # "Alt+Y" | "Ctrl+Alt+A" | "F7" | "Ctrl+Shift+Y" | "Win+Y"
    "sound_feedback": True,
    "theme": "dark",
    "clavier_font_size": 15,
    "overlay_font_size": 13,
    "show_overlay": True,
    "preferred_provider": "offline",  # "yamli" | "google" | "offline"
    "max_candidates": 6,
    "excluded_processes": list(DEFAULT_EXCLUDED_PROCESSES),
}

AVAILABLE_TOGGLE_HOTKEYS = [
    "Ctrl+Space",
    "Alt+Shift",
    "Ctrl+Shift",
    "F8",
    "F9",
    "F12",
    "CapsLock",
    "Ctrl+Alt+Y"
]

AVAILABLE_CLAVIER_HOTKEYS = [
    "Alt+Y",
    "Ctrl+Alt+A",
    "F7",
    "Ctrl+Shift+Y",
    "Win+Y"
]


class Config:
    def __init__(self):
        self._lock = threading.RLock()
        self.data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        with self._lock:
            try:
                if CONFIG_FILE.exists():
                    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                        saved = json.load(f)
                        if isinstance(saved, dict):
                            self.data.update(saved)
                            if self.data["preferred_provider"] not in ("offline", "yamli", "google"):
                                self.data["preferred_provider"] = "offline"
            except Exception as e:
                _logger.warning("Error loading config: %s", e)

    def save(self):
        with self._lock:
            tmp_path = None
            try:
                CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=str(CONFIG_FILE.parent),
                    prefix=".config_",
                    suffix=".tmp",
                    delete=False,
                ) as f:
                    tmp_path = f.name
                    json.dump(self.data, f, indent=2, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, CONFIG_FILE)
            except Exception as e:
                _logger.error("Error saving config: %s", e)
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def get(self, key, default=None):
        with self._lock:
            return self.data.get(key, default if default is not None else DEFAULT_CONFIG.get(key))

    def set(self, key, value):
        with self._lock:
            self.data[key] = value
            self.save()


# Global config singleton
config = Config()
