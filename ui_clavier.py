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
from hook_manager import INPUT, INPUT_KEYBOARD, KEYEVENTF_KEYUP, VK_CONTROL, send_inputs_atomic

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Explicit 64-bit safe Win32 prototypes (prevents HGLOBAL/LPVOID pointer truncation)
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.restype = ctypes.c_void_p
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT

# Win32 Constants
GWL_STYLE = -16
WS_THICKFRAME = 0x00040000
SW_RESTORE = 9
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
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

    # Retry briefly in case clipboard is transiently locked by another process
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
            # Ownership of h_mem transfers to Windows upon SetClipboardData success
            h_mem = None
            return True
        except Exception as e:
            print(f"[Clavier] Clipboard error: {e}")
            if h_mem:
                kernel32.GlobalFree(h_mem)
        finally:
            user32.CloseClipboard()

    # Fallback via pywin32 if available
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
        print(f"[Clavier] Clipboard fallback error: {e}")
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

    # Attach thread input to bypass Windows focus-stealing restrictions when needed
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


def _send_ctrl_v():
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


def refine_arabic_punctuation(text: str) -> str:
    """Replaces English punctuation with Arabic counterparts."""
    return text.replace("?", "؟").replace(",", "،").replace(";", "؛")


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

    def paste_into_app(self, text: str) -> bool:
        """Copies text, hides window, switches to previous app, and pastes via Ctrl+V."""
        return self._paste_fn(text)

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
        self._own_pid = os.getpid()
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

        # Track external foreground window so Paste into App works even without Alt+Y
        self._fg_thread = threading.Thread(target=self._track_foreground_loop, daemon=True)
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

    def _track_foreground_loop(self):
        while not self.is_quitting:
            try:
                cur = user32.GetForegroundWindow()
                if self._is_valid_external_window(cur):
                    self.last_external_hwnd = cur
            except Exception:
                pass
            time.sleep(0.2)

    def _on_loaded(self):
        try:
            self._hwnd = self.window.native.Handle.ToInt64()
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

    def _paste_into_app(self, text: str) -> bool:
        if not text:
            return False
        if not set_clipboard_text(text):
            return False

        target_hwnd = self.last_external_hwnd

        def _do_paste():
            self.hide()

            # Wait until our Clavier window is actually no longer foreground
            deadline = time.time() + 0.5
            while time.time() < deadline:
                cur = user32.GetForegroundWindow()
                if cur and cur != self._hwnd:
                    break
                time.sleep(0.015)

            # Focus the tracked external window if valid and not already focused
            if self._is_valid_external_window(target_hwnd):
                _force_foreground(target_hwnd)

            # Allow target app edit control to finish gaining focus
            time.sleep(0.14)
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
        if previous_hwnd and self._is_valid_external_window(previous_hwnd):
            self.last_external_hwnd = previous_hwnd
        else:
            cur = user32.GetForegroundWindow()
            if self._is_valid_external_window(cur):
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
