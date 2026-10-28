"""
Global Keyboard Hook Manager and Text Replacement Engine.
Intercepts keystrokes across any Windows application with configurable shortcuts,
reliable backspacing timing, and Arabizi number support.
"""

import ctypes
from ctypes import wintypes
import threading
import time
from typing import Callable, Optional, List
from pynput import keyboard
from config import config
from engine import YamliEngine
from ui_overlay import CandidateOverlay, HudToast

user32 = ctypes.windll.user32

# Win32 Virtual Key Constants
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_CAPITAL = 0x14  # Caps Lock
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_DELETE = 0x2E
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F12 = 0x7B
VK_OEM_7 = 0xDE  # Single quote '

# SendInput structures
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
LLKHF_INJECTED = 0x00000010

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p)
    ]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD)
    ]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p)
    ]

class _INPUTunion(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT)
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUTunion)
    ]

def send_inputs_atomic(inputs: List[INPUT]):
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    user32.SendInput(n, ctypes.byref(arr), ctypes.sizeof(INPUT))

def send_backspaces_and_unicode(backspace_count: int, replacement_text: str, is_after_space: bool = False):
    """
    Atomically deletes the typed Latin characters and types the Unicode Arabic text.
    If triggered by Space, waits 10ms to ensure the target app's message loop has committed
    the Space key before dispatching the backspaces.
    """
    def _execute():
        if is_after_space:
            time.sleep(0.010)

        # 1. Send backspaces with precise per-stroke timing
        for _ in range(backspace_count):
            down = INPUT(type=INPUT_KEYBOARD)
            down.union.ki.wVk = VK_BACK
            down.union.ki.wScan = 0
            down.union.ki.dwFlags = 0

            up = INPUT(type=INPUT_KEYBOARD)
            up.union.ki.wVk = VK_BACK
            up.union.ki.wScan = 0
            up.union.ki.dwFlags = KEYEVENTF_KEYUP

            send_inputs_atomic([down, up])
            time.sleep(0.003)

        # Brief pause to allow target application's text layout to settle
        time.sleep(0.015)

        # 2. Send Unicode Arabic replacement string
        uni_inputs = []
        for char in replacement_text:
            code = ord(char)
            down = INPUT(type=INPUT_KEYBOARD)
            down.union.ki.wVk = 0
            down.union.ki.wScan = code
            down.union.ki.dwFlags = KEYEVENTF_UNICODE
            uni_inputs.append(down)

            up = INPUT(type=INPUT_KEYBOARD)
            up.union.ki.wVk = 0
            up.union.ki.wScan = code
            up.union.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
            uni_inputs.append(up)

        if uni_inputs:
            send_inputs_atomic(uni_inputs)

    threading.Thread(target=_execute, daemon=True).start()


class HookManager:
    def __init__(
        self,
        engine: YamliEngine,
        overlay: CandidateOverlay,
        toast: HudToast,
        on_toggle_callback: Optional[Callable[[bool], None]] = None,
        on_clavier_open_callback: Optional[Callable[[], None]] = None,
        clavier_window_getter: Optional[Callable[[], Optional[int]]] = None
    ):
        self.engine = engine
        self.overlay = overlay
        self.toast = toast
        self.on_toggle_callback = on_toggle_callback
        self.on_clavier_open_callback = on_clavier_open_callback
        self.clavier_window_getter = clavier_window_getter

        self.enabled = config.get("enabled_by_default", True)
        self.buffer = ""
        self.candidates: List[str] = []
        self.last_foreground_hwnd = 0
        self.listener: Optional[keyboard.Listener] = None
        self._lock = threading.Lock()

    def start(self):
        """Starts the low-level Windows keyboard hook."""
        self.listener = keyboard.Listener(win32_event_filter=self._win32_event_filter)
        self.listener.start()

    def stop(self):
        if self.listener:
            self.listener.stop()
            self.listener = None

    def toggle(self, explicit_state: Optional[bool] = None):
        """Toggles Yamli mode between Active and Inactive."""
        if explicit_state is not None:
            self.enabled = explicit_state
        else:
            self.enabled = not self.enabled

        self.reset_buffer()
        if self.on_toggle_callback:
            self.on_toggle_callback(self.enabled)

        toggle_key_name = config.get("toggle_hotkey", "Ctrl+Space")
        if self.enabled:
            self.toast.show(f"🟢 Yamli Arabic: ON  ({toggle_key_name})", is_active=True)
        else:
            self.toast.show("⚪ Yamli: OFF (English)", is_active=False)

    def reset_buffer(self):
        with self._lock:
            self.buffer = ""
            self.candidates = []
        self.overlay.hide()

    def _is_modifier_active(self, vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def _matches_toggle_hotkey(self, vk: int, ctrl: bool, alt: bool, shift: bool) -> bool:
        hotkey = config.get("toggle_hotkey", "Ctrl+Space")
        if hotkey == "Ctrl+Space":
            return ctrl and vk == VK_SPACE and not alt
        elif hotkey == "Alt+Shift":
            return (alt and vk in (VK_SHIFT, 0xA0, 0xA1)) or (shift and vk in (VK_MENU, 0x12, 0xA4, 0xA5))
        elif hotkey == "Ctrl+Shift":
            return (ctrl and vk in (VK_SHIFT, 0xA0, 0xA1)) or (shift and vk in (VK_CONTROL, 0x11, 0xA2, 0xA3))
        elif hotkey == "F8":
            return vk == VK_F8
        elif hotkey == "F9":
            return vk == VK_F9
        elif hotkey == "F12":
            return vk == VK_F12
        elif hotkey == "CapsLock":
            return vk == VK_CAPITAL
        elif hotkey == "Ctrl+Alt+Y":
            return ctrl and alt and (vk == 0x59 or vk == ord('Y'))
        return False

    def _matches_clavier_hotkey(self, vk: int, ctrl: bool, alt: bool, shift: bool) -> bool:
        hotkey = config.get("clavier_hotkey", "Alt+Y")
        if hotkey == "Alt+Y":
            return alt and not ctrl and (vk == 0x59 or vk == ord('Y'))
        elif hotkey == "Ctrl+Alt+A":
            return ctrl and alt and (vk == 0x41 or vk == ord('A'))
        elif hotkey == "F7":
            return vk == VK_F7
        elif hotkey == "Ctrl+Shift+Y":
            return ctrl and shift and (vk == 0x59 or vk == ord('Y'))
        return False

    def _win32_event_filter(self, msg, data) -> bool:
        # Ignore injected keys from our SendInput
        if data.flags & LLKHF_INJECTED:
            return True

        # Process only keydown messages (WM_KEYDOWN = 0x0100, WM_SYSKEYDOWN = 0x0104)
        if msg not in (0x0100, 0x0104):
            return True

        vk = data.vkCode
        ctrl = self._is_modifier_active(VK_CONTROL)
        alt = self._is_modifier_active(VK_MENU)
        shift = self._is_modifier_active(VK_SHIFT)

        # 1. Configurable Toggle Hotkey
        if self._matches_toggle_hotkey(vk, ctrl, alt, shift):
            self.toggle()
            return False

        # 2. Configurable Clavier Arabe Hotkey
        if self._matches_clavier_hotkey(vk, ctrl, alt, shift):
            if self.on_clavier_open_callback:
                self.on_clavier_open_callback()
            return False

        # If Yamli mode is OFF, pass everything through untouched
        if not self.enabled:
            return True

        # Candidate selection via Alt + 1..9 (allows picking alternate candidates without interfering with Arabizi numbers)
        if alt and (0x31 <= vk <= 0x39 or 0x61 <= vk <= 0x69):
            digit = (vk - 0x30) if (0x31 <= vk <= 0x39) else (vk - 0x60)
            with self._lock:
                buf = self.buffer
                cands = list(self.candidates)

            if buf and len(cands) >= digit:
                target_word = cands[digit - 1] + " "
                # No space was typed for Alt+number, so backspace exactly len(buf) characters
                send_backspaces_and_unicode(len(buf), target_word, is_after_space=False)
                self.reset_buffer()
                return False

        # If command combination (Ctrl+C, Ctrl+V, Alt+Tab, Win keys, etc.), cancel buffer
        if (ctrl or (alt and vk not in (VK_SHIFT, VK_MENU))) and vk not in (VK_SHIFT, VK_CONTROL, VK_MENU):
            self.reset_buffer()
            return True

        # Check foreground window change:
        # Ignore our own overlay and toast windows so buffer is NEVER wiped!
        cur_hwnd = user32.GetForegroundWindow()
        overlay_hwnd = self.overlay.get_hwnd()
        toast_hwnd = self.toast.get_hwnd()

        if cur_hwnd and cur_hwnd != overlay_hwnd and cur_hwnd != toast_hwnd:
            if cur_hwnd != self.last_foreground_hwnd:
                self.last_foreground_hwnd = cur_hwnd
                self.reset_buffer()

        # Check if inside our own Clavier Arabe window
        if self.clavier_window_getter:
            clavier_hwnd = self.clavier_window_getter()
            if clavier_hwnd and cur_hwnd == clavier_hwnd:
                return True

        # Handle Space: Commit top candidate #1
        if vk == VK_SPACE:
            with self._lock:
                buf = self.buffer
                cands = list(self.candidates)

            if buf and cands:
                target_word = cands[0] + " "
                # IMPORTANT: Space is dispatched to the active application by Windows.
                # Therefore, the active window contains the word PLUS the space (len(buf) + 1 characters).
                # We send len(buf) + 1 backspaces so BOTH the space and ALL letters of the word are erased,
                # leaving NO residual first letter!
                send_backspaces_and_unicode(len(buf) + 1, target_word, is_after_space=True)
                self.reset_buffer()
                return True
            else:
                self.reset_buffer()
                return True

        # Handle Backspace
        if vk == VK_BACK:
            with self._lock:
                if self.buffer:
                    self.buffer = self.buffer[:-1]
                    new_buf = self.buffer
                else:
                    new_buf = ""

            if new_buf:
                self._update_candidates(new_buf)
            else:
                self.reset_buffer()
            return True

        # Handle Escape
        if vk == VK_ESCAPE:
            self.reset_buffer()
            return True

        # Handle Navigation / Enter / Tab: cancels composition
        if vk in (VK_RETURN, VK_TAB, VK_LEFT, VK_RIGHT, VK_UP, VK_DOWN, VK_DELETE):
            self.reset_buffer()
            return True

        # Handle Arabizi Numbers: 2, 3, 5, 6, 7, 8, 9
        # In Franco-Arabic, these are phonetic consonants:
        # 2=ء/أ, 3=ع, 5=خ, 6=ط, 7=ح, 8=ق, 9=ص
        # Append them directly to the buffer as letters!
        if (0x31 <= vk <= 0x39) or (0x61 <= vk <= 0x69):
            digit_char = chr(0x30 + (vk - 0x30 if 0x31 <= vk <= 0x39 else vk - 0x60))
            if digit_char in "2356789":
                self._append_to_buffer(digit_char)
                return True
            else:
                self.reset_buffer()
                return True

        # Handle Arabizi Letters (A-Z)
        if 0x41 <= vk <= 0x5A:
            char = chr(vk).lower()
            self._append_to_buffer(char)
            return True

        # Handle Apostrophe ' (used in 3', 7', 6', 9' for gh, kh, z', d')
        if vk == VK_OEM_7:
            with self._lock:
                has_buf = bool(self.buffer)
            if has_buf:
                self._append_to_buffer("'")
                return True

        # Any other key (punctuation, etc.) clears composition
        self.reset_buffer()
        return True

    def _append_to_buffer(self, char: str):
        with self._lock:
            self.buffer += char
            current = self.buffer

        self._update_candidates(current)

    def _update_candidates(self, word: str):
        # 1. Instant local preview (0.001ms)
        instant_cands = self.engine.instant_transliterate(word)
        with self._lock:
            self.candidates = instant_cands
        
        if config.get("show_overlay", True):
            self.overlay.show_candidates(word, instant_cands)

        # 2. Async online enrichment from Yamli cloud engine
        def on_enriched(query_word, cloud_cands):
            with self._lock:
                if self.buffer == query_word and cloud_cands:
                    self.candidates = cloud_cands
                    if config.get("show_overlay", True):
                        self.overlay.show_candidates(query_word, cloud_cands)

        self.engine.transliterate_async(word, on_enriched)
