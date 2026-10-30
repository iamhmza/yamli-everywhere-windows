"""
Clavier Arabe Pop-up Window - Obsidian / Fluent Design powered by Edge WebView2.
Matches the official Yamli Everywhere HTML/CSS design specs:
- Custom titlebar with brand badge, version tag, and window controls (minimize, maximize, close)
- Toolbar with Online Engine status, font size stepper (A- 15 A+), theme toggle, and guide/settings links
- Action row: "Paste into App [Ctrl+V]", "Copy", "Clear"
- Dual-card editor: Franco/Arabizi input with instant conversion to elegant RTL Arabic
- Middle divider with [SPACE] CONVERTED TO ARABIC badge
- Card footer with inline Arabizi cheatsheet and live character/word statistics
- Bottom status bar with keycap shortcut indicators
- Built-in Arabizi numbers guide and Settings modals
"""

import sys
import os
from pathlib import Path
import ctypes
from ctypes import wintypes
import time
import threading
from typing import Optional, Callable, Dict, Any
import webview

from engine import YamliEngine
from config import config, APP_VERSION

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Win32 Constants
GWL_STYLE = -16
WS_THICKFRAME = 0x00040000
VK_CONTROL = 0x11
KEYEVENTF_KEYUP = 0x0002

def set_clipboard_text(text: str) -> bool:
    """Copies Unicode text to the Windows Clipboard."""
    try:
        user32.OpenClipboard(0)
        user32.EmptyClipboard()
        text_bytes = (text + '\0').encode('utf-16le')
        # GMEM_MOVEABLE = 0x0002
        h_mem = kernel32.GlobalAlloc(0x0002, len(text_bytes))
        p_mem = kernel32.GlobalLock(h_mem)
        ctypes.cdll.msvcrt.memcpy(ctypes.c_void_p(p_mem), text_bytes, len(text_bytes))
        kernel32.GlobalUnlock(h_mem)
        # CF_UNICODETEXT = 13
        user32.SetClipboardData(13, h_mem)
        user32.CloseClipboard()
        return True
    except Exception as e:
        print(f"[Clavier] Clipboard error: {e}")
        return False

def refine_arabic_punctuation(text: str) -> str:
    """Replaces English punctuation with Arabic counterparts."""
    return text.replace("?", "؟").replace(",", "،").replace(";", "؛")


class ClavierJsApi:
    """JavaScript API bridge exposed to the WebView."""
    def __init__(
        self,
        transliterate_fn: Callable[[str], str],
        paste_fn: Callable[[str], None],
        copy_fn: Callable[[str], bool],
        save_font_size_fn: Callable[[int], None],
        save_theme_fn: Callable[[str], None],
        save_settings_fn: Callable[[Dict[str, Any]], None],
        get_config_fn: Callable[[], Dict[str, Any]],
        minimize_fn: Callable[[], None],
        toggle_maximize_fn: Callable[[], None],
        hide_fn: Callable[[], None]
    ):
        self._transliterate_fn = transliterate_fn
        self._paste_fn = paste_fn
        self._copy_fn = copy_fn
        self._save_font_size_fn = save_font_size_fn
        self._save_theme_fn = save_theme_fn
        self._save_settings_fn = save_settings_fn
        self._get_config_fn = get_config_fn
        self._minimize_fn = minimize_fn
        self._toggle_maximize_fn = toggle_maximize_fn
        self._hide_fn = hide_fn

    def transliterate_text(self, text: str) -> str:
        """Transliterates multi-line Franco text to Arabic."""
        return self._transliterate_fn(text)

    def copy_arabic(self, text: str) -> bool:
        """Copies the Arabic text to the clipboard."""
        return self._copy_fn(text)

    def paste_into_app(self, text: str):
        """Copies text, hides window, switches to previous app, and pastes via Ctrl+V."""
        self._paste_fn(text)

    def save_font_size(self, size: int):
        """Updates and persists the font size."""
        self._save_font_size_fn(size)

    def save_theme(self, theme: str):
        """Updates and persists the theme."""
        self._save_theme_fn(theme)

    def get_config(self) -> Dict[str, Any]:
        """Returns the current application settings to the frontend."""
        return self._get_config_fn()

    def save_settings(self, settings_dict: Dict[str, Any]):
        """Persists updated settings from the settings modal."""
        self._save_settings_fn(settings_dict)

    def minimize(self):
        """Minimizes the window."""
        self._minimize_fn()

    def toggle_maximize(self):
        """Toggles between maximized and restored window states."""
        self._toggle_maximize_fn()

    def hide(self):
        """Hides the window to the tray."""
        self._hide_fn()


class ClavierArabeWindow:
    def __init__(
        self,
        engine: YamliEngine,
        on_settings_saved_callback: Optional[Callable[[], None]] = None,
        on_theme_changed_callback: Optional[Callable[[str], None]] = None
    ):
        self.engine = engine
        self.on_settings_saved_callback = on_settings_saved_callback
        self.on_theme_changed_callback = on_theme_changed_callback

        self.last_external_hwnd = 0
        self._hwnd = 0
        self.is_quitting = False

        # Locate HTML asset
        asset_html = Path(__file__).parent / "assets" / "clavier.html"
        if not asset_html.exists():
            asset_html = Path.home() / "Downloads" / "yamli_UI_v2.html"

        self.api = ClavierJsApi(
            transliterate_fn=self._transliterate_text,
            paste_fn=self._paste_into_app,
            copy_fn=set_clipboard_text,
            save_font_size_fn=self._save_font_size,
            save_theme_fn=self._save_theme,
            save_settings_fn=self._save_settings,
            get_config_fn=self._get_config,
            minimize_fn=self._minimize,
            toggle_maximize_fn=self._toggle_maximize,
            hide_fn=self.hide
        )

        # Create webview window
        self.window = webview.create_window(
            title=f"Yamli - Clavier Arabe v{APP_VERSION}",
            url=str(asset_html.resolve()),
            js_api=self.api,
            width=1000,
            height=720,
            min_size=(800, 560),
            frameless=True,
            easy_drag=False  # Handled natively by .pywebview-drag-region
        )

        self.window.events.loaded += self._on_loaded
        self.window.events.closing += self._on_closing

    def _on_loaded(self):
        try:
            self._hwnd = self.window.native.Handle.ToInt32()
            # Enable WS_THICKFRAME for native Windows snap and resize handles
            style = user32.GetWindowLongW(self._hwnd, GWL_STYLE)
            user32.SetWindowLongW(self._hwnd, GWL_STYLE, style | WS_THICKFRAME)
        except Exception as e:
            print(f"[Clavier] Native handle setup warning: {e}")

    def _on_closing(self):
        if not self.is_quitting:
            self.window.hide()
            return False
        return True

    def _transliterate_text(self, text: str) -> str:
        try:
            if not text.strip():
                return ""
            raw = self.engine.transliterate_text_block(text)
            return refine_arabic_punctuation(raw)
        except Exception as e:
            print(f"[Clavier] Transliterate error: {e}")
            return ""

    def _paste_into_app(self, text: str):
        def _do_paste():
            set_clipboard_text(text)
            self.hide()
            time.sleep(0.08)

            target_hwnd = self.last_external_hwnd
            if target_hwnd and user32.IsWindow(target_hwnd):
                user32.SetForegroundWindow(target_hwnd)
            time.sleep(0.12)

            # Synthesize Ctrl+V
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(ord('V'), 0, 0, 0)
            user32.keybd_event(ord('V'), 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

        threading.Thread(target=_do_paste, daemon=True).start()

    def _save_font_size(self, size: int):
        config.set("clavier_font_size", int(size))

    def _save_theme(self, theme: str):
        config.set("theme", str(theme))
        if self.on_theme_changed_callback:
            self.on_theme_changed_callback(str(theme))

    def _get_config(self) -> Dict[str, Any]:
        return {
            "theme": config.get("theme", "dark"),
            "clavier_font_size": config.get("clavier_font_size", 15),
            "toggle_hotkey": config.get("toggle_hotkey", "Ctrl+Space"),
            "clavier_hotkey": config.get("clavier_hotkey", "Alt+Y"),
            "preferred_provider": config.get("preferred_provider", "yamli"),
            "sound_feedback": config.get("sound_feedback", True),
            "version": APP_VERSION
        }

    def _save_settings(self, settings_dict: Dict[str, Any]):
        for k, v in settings_dict.items():
            config.set(k, v)
        if self.on_settings_saved_callback:
            self.on_settings_saved_callback()

    def _minimize(self):
        try:
            self.window.minimize()
        except Exception:
            pass

    def _toggle_maximize(self):
        try:
            if self.window.maximized:
                self.window.restore()
            else:
                self.window.maximize()
        except Exception:
            pass

    def get_hwnd(self) -> int:
        return self._hwnd

    def show(self, previous_hwnd: int = 0):
        """Shows and focuses the Clavier Arabe window."""
        if previous_hwnd:
            self.last_external_hwnd = previous_hwnd
        else:
            cur = user32.GetForegroundWindow()
            if cur != self.get_hwnd():
                self.last_external_hwnd = cur

        try:
            self.window.show()
            self.window.restore()
            self.window.focus()
            self.window.evaluate_js("document.getElementById('francoInput')?.focus();")
        except Exception as e:
            print(f"[Clavier] Show error: {e}")

    def hide(self):
        """Hides the window to the tray."""
        try:
            self.window.hide()
        except Exception as e:
            print(f"[Clavier] Hide error: {e}")

    def apply_theme(self, theme: Optional[str] = None):
        """Updates the HTML theme attribute."""
        t = theme or config.get("theme", "dark")
        try:
            self.window.evaluate_js(f"document.documentElement.setAttribute('data-theme', '{t}');")
        except Exception:
            pass

    def start(self):
        """Starts the pywebview main loop (blocking on main thread)."""
        webview.start()

    def destroy(self):
        """Closes and destroys the window on app exit."""
        self.is_quitting = True
        try:
            self.window.destroy()
        except Exception:
            pass
