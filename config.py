"""
Configuration manager for Yamli Everywhere.
Handles persistent settings (hotkeys, sound, themes, font sizes, providers).
"""

import json
import os
from pathlib import Path

APP_NAME = "Yamli Everywhere"
APP_VERSION = "0.2.0"

CONFIG_FILE = Path(os.environ.get("APPDATA", str(Path.home()))) / "YamliEverywhere" / "config.json"

DEFAULT_CONFIG = {
    "enabled_by_default": True,
    "toggle_hotkey": "Ctrl+Space",  # "Ctrl+Space" | "Alt+Shift" | "Ctrl+Shift" | "F8" | "F9" | "F12" | "CapsLock"
    "clavier_hotkey": "Alt+Y",       # "Alt+Y" | "Ctrl+Alt+A" | "F7" | "Ctrl+Shift+Y"
    "sound_feedback": True,
    "theme": "dark",
    "clavier_font_size": 15,
    "overlay_font_size": 13,
    "show_overlay": True,
    "preferred_provider": "yamli",  # "yamli" | "google" | "offline"
    "max_candidates": 6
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
        self.data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    self.data.update(saved)
        except Exception as e:
            print(f"[Config] Error loading config: {e}")

    def save(self):
        try:
            CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[Config] Error saving config: {e}")

    def get(self, key, default=None):
        return self.data.get(key, default if default is not None else DEFAULT_CONFIG.get(key))

    def set(self, key, value):
        self.data[key] = value
        self.save()

# Global config singleton
config = Config()
