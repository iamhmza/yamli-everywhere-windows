"""
Clavier Arabe Pop-up Window - Obsidian / Fluent Design powered by Edge WebView2.
Uses pre-compiled static CSS/JS with strict CSP, centralized 64-bit safe Win32
prototypes, and event-driven SetWinEventHook foreground window tracking.
"""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional
import webview

from config import APP_VERSION, config
from engine import YamliEngine
from logging_utils import get_logger
from win32_utils import (
    CF_UNICODETEXT,
    EVENT_SYSTEM_FOREGROUND,
    GMEM_MOVEABLE,
    GWL_STYLE,
    INPUT,
    INPUT_KEYBOARD,
    KEYEVENTF_KEYUP,
    SW_RESTORE,
    VK_CONTROL,
    WINEVENT_OUTOFCONTEXT,
    WINEVENTPROC,
    WM_QUIT,
    WS_THICKFRAME,
    kernel32,
    send_inputs_atomic,
    user32,
)

_logger = get_logger("clavier")
VK_V = 0x56

IGNORED_WINDOW_CLASSES = {
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "TopLevelWindowForOverflowXamlIsland",
    "Progman",
    "WorkerW",
}


def set_clipboard_text(text: str) -> bool:
    """Copies Unicode text to the Windows Clipboard safely on 64-bit Windows."""
    if not text:
        return False

    text_bytes = (text + "\0").encode("utf-16le")

    opened = False
    for _ in range(8):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.015)

    if opened:
        h_mem = None
        try:
            user32.EmptyClipboard()
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(text_bytes))
            if not h_mem:
                raise MemoryError("GlobalAlloc returned NULL")
            p_mem = kernel32.GlobalLock(h_mem)
            if not p_mem:
                raise MemoryError("GlobalLock returned NULL")
            try:
                ctypes.memmove(p_mem, text_bytes, len(text_bytes))
            finally:
                kernel32.GlobalUnlock(h_mem)

            if not user32.SetClipboardData(CF_UNICODETEXT, h_mem):
                raise OSError("SetClipboardData failed")
            h_mem = None
            return True
        except Exception as e:
            _logger.warning("Clipboard error: %s", e)
            if h_mem:
                kernel32.GlobalFree(h_mem)
        finally:
            user32.CloseClipboard()

    try:
        import win32clipboard
        import win32con
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            return True
        finally:
            win32clipboard.CloseClipboard()
    except Exception as e:
        _logger.warning("Clipboard fallback error: %s", e)
        return False


def _force_foreground(target_hwnd: int) -> bool:
    """Reliably restores and brings an external target window into keyboard focus."""
    if not target_hwnd or not user32.IsWindow(target_hwnd):
        return False
    if user32.IsIconic(target_hwnd):
        user32.ShowWindow(target_hwnd, SW_RESTORE)
    if user32.GetForegroundWindow() == target_hwnd:
        return True

    user32.SetForegroundWindow(target_hwnd)
    if user32.GetForegroundWindow() == target_hwnd:
        return True

    fg_hwnd = user32.GetForegroundWindow()
    target_tid = user32.GetWindowThreadProcessId(target_hwnd, None)
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
    cur_tid = kernel32.GetCurrentThreadId()

    attached_fg = False
    attached_target = False
    try:
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if target_tid and target_tid != cur_tid and target_tid != fg_tid:
            attached_target = bool(user32.AttachThreadInput(cur_tid, target_tid, True))
        user32.SetForegroundWindow(target_hwnd)
        user32.BringWindowToTop(target_hwnd)
    finally:
        if attached_target:
            user32.AttachThreadInput(cur_tid, target_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)

    return user32.GetForegroundWindow() == target_hwnd


def _send_ctrl_v() -> None:
    """Dispatches an atomic Ctrl+V keystroke via Win32 SendInput."""
    scan_ctrl = user32.MapVirtualKeyW(VK_CONTROL, 0)
    scan_v = user32.MapVirtualKeyW(VK_V, 0)

    def _key(vk: int, scan: int, flags: int = 0) -> INPUT:
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.union.ki.wVk = vk
        inp.union.ki.wScan = scan
        inp.union.ki.dwFlags = flags
        return inp

    send_inputs_atomic([
        _key(VK_CONTROL, scan_ctrl, 0),
        _key(VK_V, scan_v, 0),
        _key(VK_V, scan_v, KEYEVENTF_KEYUP),
        _key(VK_CONTROL, scan_ctrl, KEYEVENTF_KEYUP),
    ])


_LINK = re.compile(r"((?:https?://|www\.)[^\s<]+)", re.IGNORECASE)
_PUNCTUATION = str.maketrans("?,;", "؟،؛")


def refine_arabic_punctuation(text: str) -> str:
    """Keep query strings and other URL punctuation intact."""
    return "".join(
        part if i % 2 else part.translate(_PUNCTUATION)
        for i, part in enumerate(_LINK.split(text))
    )


def _resolve_asset_html() -> Path:
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    asset_html = base_dir / "assets" / "clavier.html"
    if not asset_html.exists():
        raise FileNotFoundError(f"Clavier UI asset not found: {asset_html}")
    return asset_html.resolve()


class ClavierJsApi:
    """JavaScript API bridge exposed to the WebView."""

    def __init__(
        self,
        transliterate_fn: Callable[[str], str],
        paste_fn: Callable[[str], bool],
        copy_fn: Callable[[str], bool],
        save_font_size_fn: Callable[[int], None],
        save_theme_fn: Callable[[str], None],
        save_settings_fn: Callable[[Dict[str, Any]], None],
        get_config_fn: Callable[[], Dict[str, Any]],
        minimize_fn: Callable[[], None],
        toggle_maximize_fn: Callable[[], None],
        hide_fn: Callable[[], None],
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
        return self._transliterate_fn(text)

    def copy_arabic(self, text: str) -> bool:
        return self._copy_fn(text)

    def paste_into_app(self, text: str) -> bool:
        return self._paste_fn(text)

    def save_font_size(self, size: int):
        self._save_font_size_fn(size)

    def save_theme(self, theme: str):
        self._save_theme_fn(theme)

    def get_config(self) -> Dict[str, Any]:
        return self._get_config_fn()

    def save_settings(self, settings_dict: Dict[str, Any]):
        self._save_settings_fn(settings_dict)

    def minimize(self):
        self._minimize_fn()

    def toggle_maximize(self):
        self._toggle_maximize_fn()

    def hide(self):
        self._hide_fn()


class ClavierArabeWindow:
    def __init__(
        self,
        engine: YamliEngine,
        on_settings_saved_callback: Optional[Callable[[], None]] = None,
        on_theme_changed_callback: Optional[Callable[[str], None]] = None,
    ):
        self.engine = engine
        self.on_settings_saved_callback = on_settings_saved_callback
        self.on_theme_changed_callback = on_theme_changed_callback

        self.last_external_hwnd = 0
        self._hwnd = 0
        self._own_pid = os.getpid()
        self.is_quitting = False
        self._fg_thread_id = 0
        self._fg_hook_proc = None

        asset_html = _resolve_asset_html()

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
            hide_fn=self.hide,
        )

        self.window = webview.create_window(
            title=f"Yamli - Clavier Arabe v{APP_VERSION}",
            url=str(asset_html),
            js_api=self.api,
            width=1000,
            height=720,
            min_size=(800, 560),
            frameless=True,
            easy_drag=False,
        )

        self.window.events.loaded += self._on_loaded
        self.window.events.closing += self._on_closing

        # Seed initial external foreground window before Clavier takes focus
        cur_fg = user32.GetForegroundWindow() or 0
        if self._is_valid_external_window(cur_fg):
            self.last_external_hwnd = cur_fg

        # Event-driven foreground tracking via SetWinEventHook (zero idle polling)
        self._fg_thread = threading.Thread(
            target=self._run_foreground_hook_loop, daemon=True, name="yamli-fg-hook"
        )
        self._fg_thread.start()

    def _is_valid_external_window(self, hwnd: int) -> bool:
        if not hwnd or hwnd == self._hwnd:
            return False
        if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == self._own_pid:
            return False
        class_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_buf, 256)
        return class_buf.value not in IGNORED_WINDOW_CLASSES

    def _run_foreground_hook_loop(self) -> None:
        self._fg_thread_id = kernel32.GetCurrentThreadId()

        def _on_win_event(hWinEventHook, event, hwnd, idObject, idChild, dwEventThread, dwmsEventTime):
            try:
                if hwnd and self._is_valid_external_window(hwnd):
                    self.last_external_hwnd = hwnd
            except Exception:
                pass

        # Keep strong reference to prevent GC of the C callback
        self._fg_hook_proc = WINEVENTPROC(_on_win_event)
        hook_handle = user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            None,
            self._fg_hook_proc,
            0,
            0,
            WINEVENT_OUTOFCONTEXT,
        )
        if not hook_handle:
            return

        msg = wintypes.MSG()
        try:
            while not self.is_quitting and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            user32.UnhookWinEvent(hook_handle)

    def _on_loaded(self):
        try:
            self._hwnd = self.window.native.Handle.ToInt64()
            style = user32.GetWindowLongW(self._hwnd, GWL_STYLE)
            user32.SetWindowLongW(self._hwnd, GWL_STYLE, style | WS_THICKFRAME)
        except Exception as e:
            _logger.warning("Native handle setup warning: %s", e)

    def _on_closing(self):
        if not self.is_quitting:
            self.window.hide()
            return False
        return True

    def _transliterate_text(self, text: str) -> str:
        try:
            if not text.strip():
                return ""
            provider = config.get("preferred_provider", "offline")
            raw = self.engine.transliterate_text_block(text, preferred_provider=provider)
            return refine_arabic_punctuation(raw)
        except Exception as e:
            _logger.warning("Transliterate error: %s", e)
            return ""

    def _paste_into_app(self, text: str) -> bool:
        target_hwnd = self.last_external_hwnd
        if not text or not self._is_valid_external_window(target_hwnd):
            return False
        if not set_clipboard_text(text):
            return False

        def _do_paste():
            self.hide()

            deadline = time.time() + 0.5
            while time.time() < deadline:
                cur = user32.GetForegroundWindow()
                if cur and cur != self._hwnd:
                    break
                time.sleep(0.015)

            if not self._is_valid_external_window(target_hwnd) or not _force_foreground(target_hwnd):
                return

            time.sleep(0.14)
            if user32.GetForegroundWindow() == target_hwnd:
                _send_ctrl_v()

        threading.Thread(target=_do_paste, daemon=True).start()
        return True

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
            "preferred_provider": config.get("preferred_provider", "offline"),
            "show_overlay": config.get("show_overlay", True),
            "sound_feedback": config.get("sound_feedback", True),
            "is_online": self.engine.is_online(),
            "version": APP_VERSION,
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
        if previous_hwnd and self._is_valid_external_window(previous_hwnd):
            self.last_external_hwnd = previous_hwnd
        else:
            cur = user32.GetForegroundWindow() or 0
            if self._is_valid_external_window(cur):
                self.last_external_hwnd = cur

        try:
            self.window.show()
            self.window.restore()
            if self._hwnd:
                _force_foreground(self._hwnd)
            self.window.evaluate_js("document.getElementById('francoInput')?.focus();")
        except Exception as e:
            _logger.warning("Show error: %s", e)

    def open_settings(self):
        """Shows Clavier Arabe window and opens its unified Settings modal."""
        self.show()
        try:
            self.window.evaluate_js("window.openSettingsModal && window.openSettingsModal();")
        except Exception as e:
            _logger.warning("Open settings error: %s", e)

    def hide(self):
        """Hides the window to the tray."""
        try:
            self.window.hide()
        except Exception as e:
            _logger.warning("Hide error: %s", e)

    def apply_theme(self, theme: Optional[str] = None):
        """Updates the HTML theme safely."""
        t = theme or config.get("theme", "dark")
        try:
            self.window.evaluate_js(f"window.applyThemeUI && window.applyThemeUI({json.dumps(t)});")
        except Exception:
            pass

    def update_engine_status(self):
        """Updates the UI engine status badge from current config/engine state."""
        provider = config.get("preferred_provider", "offline")
        online = self.engine.is_online()
        try:
            self.window.evaluate_js(
                f"window.updateEngineBadge && window.updateEngineBadge({json.dumps(provider)}, {json.dumps(online)});"
            )
        except Exception:
            pass

    def start(self):
        """Starts the pywebview main loop (blocking on main thread)."""
        webview.start()

    def destroy(self):
        """Closes the foreground hook and destroys the window on app exit."""
        self.is_quitting = True
        if self._fg_thread_id:
            try:
                user32.PostThreadMessageW(self._fg_thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        try:
            self.window.destroy()
        except Exception:
            pass
