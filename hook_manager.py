"""
Global Keyboard Hook Manager and Text Replacement Engine.
Intercepts keystrokes across any Windows application with configurable shortcuts,
layout-aware decoding (QWERTY/AZERTY/Shift), serialized SendInput, and password/app exclusions.
"""

from concurrent.futures import ThreadPoolExecutor
import queue
import threading
import time
from typing import Callable, Dict, List, Optional
from pynput import keyboard

from config import config
from engine import YamliEngine
from logging_utils import get_logger
from uia_utils import is_uia_password_focused
from ui_overlay import CandidateOverlay, HudToast

_logger = get_logger("hook")
from win32_utils import (
    INPUT,
    INPUT_KEYBOARD,
    KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE,
    LLKHF_INJECTED,
    VK_CAPITAL,
    VK_CONTROL,
    VK_MENU,
    VK_SHIFT,
    get_process_name,
    is_password_control_focused,
    send_inputs_atomic,
    translate_vk_to_char,
    user32,
)

# Win32 Virtual Key Constants
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_DELETE = 0x2E
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F12 = 0x7B

_MODIFIER_VKS = {
    VK_SHIFT, 0xA0, 0xA1,
    VK_CONTROL, 0xA2, 0xA3,
    VK_MENU, 0xA4, 0xA5,
    VK_LWIN, VK_RWIN,
    VK_CAPITAL,
}


class _InputDispatcher:
    """Serializes SendInput replacement sequences on a single worker thread."""

    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._worker, daemon=True, name="yamli-sendinput")
        self._thread.start()

    def enqueue(self, backspace_count: int, replacement_text: str, is_after_space: bool) -> None:
        self._queue.put((backspace_count, replacement_text, is_after_space))

    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                break
            backspace_count, replacement_text, is_after_space = item
            try:
                self._execute(backspace_count, replacement_text, is_after_space)
            except Exception as e:
                _logger.warning("Hook dispatcher error: %s", e)
            finally:
                self._queue.task_done()

    @staticmethod
    def _execute(backspace_count: int, replacement_text: str, is_after_space: bool) -> None:
        if is_after_space:
            time.sleep(0.010)

        for _ in range(backspace_count):
            down = INPUT(type=INPUT_KEYBOARD)
            down.union.ki.wVk = VK_BACK
            up = INPUT(type=INPUT_KEYBOARD)
            up.union.ki.wVk = VK_BACK
            up.union.ki.dwFlags = KEYEVENTF_KEYUP
            send_inputs_atomic([down, up])
            time.sleep(0.003)

        time.sleep(0.015)

        uni_inputs: List[INPUT] = []
        raw_utf16 = replacement_text.encode("utf-16-le")
        for i in range(0, len(raw_utf16), 2):
            code_unit = int.from_bytes(raw_utf16[i : i + 2], "little")
            down = INPUT(type=INPUT_KEYBOARD)
            down.union.ki.wVk = 0
            down.union.ki.wScan = code_unit
            down.union.ki.dwFlags = KEYEVENTF_UNICODE
            uni_inputs.append(down)

            up = INPUT(type=INPUT_KEYBOARD)
            up.union.ki.wVk = 0
            up.union.ki.wScan = code_unit
            up.union.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
            uni_inputs.append(up)

        if uni_inputs:
            send_inputs_atomic(uni_inputs)


_dispatcher = _InputDispatcher()


def send_backspaces_and_unicode(backspace_count: int, replacement_text: str, is_after_space: bool = False):
    """
    Queues deletion of typed Latin characters and insertion of Unicode Arabic text
    on a single serialized worker thread.
    """
    _dispatcher.enqueue(backspace_count, replacement_text, is_after_space)


class HookManager:
    def __init__(
        self,
        engine: YamliEngine,
        overlay: CandidateOverlay,
        toast: HudToast,
        on_toggle_callback: Optional[Callable[[bool], None]] = None,
        on_clavier_open_callback: Optional[Callable[[], None]] = None,
        clavier_window_getter: Optional[Callable[[], Optional[int]]] = None,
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
        self._debounce_timer: Optional[threading.Timer] = None
        self._process_cache: Dict[int, str] = {}
        self._uia_password_active = False
        self._uia_check_pending = False
        self._uia_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="yamli-uia")

    def start(self):
        """Starts the low-level Windows keyboard hook."""
        self.listener = keyboard.Listener(win32_event_filter=self._win32_event_filter)
        self.listener.start()

    def stop(self):
        self._cancel_debounce()
        if self.listener:
            self.listener.stop()
            self.listener = None
        self._uia_executor.shutdown(wait=False, cancel_futures=True)

    def _cancel_debounce(self):
        with self._lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
                self._debounce_timer = None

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
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
                self._debounce_timer = None
        self.overlay.hide()

    def _is_modifier_active(self, vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def _refresh_uia_password_async(self) -> None:
        if self._uia_check_pending:
            return
        self._uia_check_pending = True

        def _check():
            try:
                is_pwd = is_uia_password_focused()
                self._uia_password_active = is_pwd
                if is_pwd:
                    self.reset_buffer()
            except Exception:
                self._uia_password_active = False
            finally:
                self._uia_check_pending = False

        try:
            self._uia_executor.submit(_check)
        except RuntimeError:
            self._uia_check_pending = False

    def _is_hwnd_excluded(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        proc = self._process_cache.get(hwnd)
        if proc is None:
            proc = get_process_name(hwnd)
            if len(self._process_cache) > 128:
                self._process_cache.clear()
            self._process_cache[hwnd] = proc
        excluded = {p.lower() for p in (config.get("excluded_processes", []) or [])}
        if proc and proc in excluded:
            return True
        if is_password_control_focused(hwnd):
            return True
        return self._uia_password_active

    def _matches_toggle_hotkey(self, vk: int, ctrl: bool, alt: bool, shift: bool) -> bool:
        hotkey = config.get("toggle_hotkey", "Ctrl+Space")
        if hotkey == "Ctrl+Space":
            return ctrl and vk == VK_SPACE and not alt
        elif hotkey == "Alt+Shift":
            return (alt and vk in (VK_SHIFT, 0xA0, 0xA1)) or (shift and vk in (VK_MENU, 0xA4, 0xA5))
        elif hotkey == "Ctrl+Shift":
            return (ctrl and vk in (VK_SHIFT, 0xA0, 0xA1)) or (shift and vk in (VK_CONTROL, 0xA2, 0xA3))
        elif hotkey == "F8":
            return vk == VK_F8
        elif hotkey == "F9":
            return vk == VK_F9
        elif hotkey == "F12":
            return vk == VK_F12
        elif hotkey == "CapsLock":
            return vk == VK_CAPITAL
        elif hotkey == "Ctrl+Alt+Y":
            return ctrl and alt and vk == 0x59
        return False

    def _matches_clavier_hotkey(
        self, vk: int, ctrl: bool, alt: bool, shift: bool, win: bool = False
    ) -> bool:
        hotkey = config.get("clavier_hotkey", "Alt+Y")
        if hotkey == "Alt+Y":
            return alt and not ctrl and not win and vk == 0x59
        elif hotkey == "Ctrl+Alt+A":
            return ctrl and alt and not win and vk == 0x41
        elif hotkey == "F7":
            return vk == VK_F7
        elif hotkey == "Ctrl+Shift+Y":
            return ctrl and shift and not win and vk == 0x59
        elif hotkey == "Win+Y":
            return win and not ctrl and not alt and vk == 0x59
        return False

    def _win32_event_filter(self, msg, data) -> bool:
        # Ignore injected keys from SendInput
        if data.flags & LLKHF_INJECTED:
            return True

        # Process only keydown messages (WM_KEYDOWN = 0x0100, WM_SYSKEYDOWN = 0x0104)
        if msg not in (0x0100, 0x0104):
            return True

        vk = data.vkCode
        ctrl = self._is_modifier_active(VK_CONTROL)
        alt = self._is_modifier_active(VK_MENU)
        shift = self._is_modifier_active(VK_SHIFT)
        win = self._is_modifier_active(VK_LWIN) or self._is_modifier_active(VK_RWIN)

        # 1. Configurable Toggle Hotkey
        if self._matches_toggle_hotkey(vk, ctrl, alt, shift):
            self.toggle()
            return False

        # 2. Configurable Clavier Arabe Hotkey
        if self._matches_clavier_hotkey(vk, ctrl, alt, shift, win):
            if self.on_clavier_open_callback:
                self.on_clavier_open_callback()
            return False

        # If Yamli mode is OFF, pass everything through untouched
        if not self.enabled:
            return True

        # Allow bare modifier presses (Shift for capitals/AZERTY digits, etc.) without clearing buffer
        if vk in _MODIFIER_VKS:
            return True

        # Candidate selection via Alt + 1..9
        if alt and (0x31 <= vk <= 0x39 or 0x61 <= vk <= 0x69):
            digit = (vk - 0x30) if (0x31 <= vk <= 0x39) else (vk - 0x60)
            with self._lock:
                buf = self.buffer
                cands = list(self.candidates)

            if buf and len(cands) >= digit:
                target_word = cands[digit - 1] + " "
                send_backspaces_and_unicode(len(buf), target_word, is_after_space=False)
                self.reset_buffer()
                return False

        # Command combinations cancel composition
        if ctrl or alt or win:
            self.reset_buffer()
            return True

        # Check foreground window change (ignoring our own overlay and toast)
        cur_hwnd = user32.GetForegroundWindow() or 0
        overlay_hwnd = self.overlay.get_hwnd()
        toast_hwnd = self.toast.get_hwnd()

        if cur_hwnd and cur_hwnd != overlay_hwnd and cur_hwnd != toast_hwnd:
            if cur_hwnd != self.last_foreground_hwnd:
                self.last_foreground_hwnd = cur_hwnd
                self._uia_password_active = False
                self.reset_buffer()
                self._refresh_uia_password_async()

        # Skip hooking inside our own Clavier Arabe window
        if self.clavier_window_getter:
            clavier_hwnd = self.clavier_window_getter()
            if clavier_hwnd and cur_hwnd == clavier_hwnd:
                return True

        # Refresh async UIA password detection on new word boundaries without blocking hook
        if not self.buffer:
            self._refresh_uia_password_async()

        # Privacy & security: skip password fields and excluded password managers
        if self._is_hwnd_excluded(cur_hwnd):
            self.reset_buffer()
            return True

        # Handle Space: Commit top candidate #1
        if vk == VK_SPACE:
            with self._lock:
                buf = self.buffer
                cands = list(self.candidates)

            if buf and cands:
                target_word = cands[0] + " "
                send_backspaces_and_unicode(len(buf) + 1, target_word, is_after_space=True)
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

        # Handle Escape & Navigation keys
        if vk in (VK_ESCAPE, VK_RETURN, VK_TAB, VK_LEFT, VK_RIGHT, VK_UP, VK_DOWN, VK_DELETE):
            self.reset_buffer()
            return True

        # Layout-aware character translation (supports QWERTY, AZERTY, Shift+digit symbols)
        ch = translate_vk_to_char(vk, data.scanCode, shift, ctrl, alt, cur_hwnd)
        if ch:
            lower = ch.lower()
            if ("a" <= lower <= "z") or (lower in "2356789"):
                self._append_to_buffer(lower)
                return True
            if ch == "'":
                with self._lock:
                    has_buf = bool(self.buffer)
                if has_buf:
                    self._append_to_buffer("'")
                    return True

        # Any other key (punctuation, @, #, other digits, etc.) clears composition
        self.reset_buffer()
        return True

    def _append_to_buffer(self, char: str):
        with self._lock:
            self.buffer += char
            current = self.buffer

        self._update_candidates(current)

    def _update_candidates(self, word: str):
        # 1. Instant local preview (0ms)
        instant_cands = self.engine.instant_transliterate(word)
        with self._lock:
            self.candidates = instant_cands
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
                self._debounce_timer = None

        if config.get("show_overlay", True):
            self.overlay.show_candidates(word, instant_cands)

        # 2. Debounced async online enrichment respecting preferred_provider
        def on_enriched(query_word, cloud_cands):
            with self._lock:
                if self.buffer == query_word and cloud_cands:
                    self.candidates = cloud_cands
                else:
                    return
            if config.get("show_overlay", True):
                self.overlay.show_candidates(query_word, cloud_cands)

        def trigger_async():
            if self._uia_password_active:
                self.reset_buffer()
                return
            self.engine.transliterate_async(word, on_enriched)

        timer = threading.Timer(0.08, trigger_async)
        timer.daemon = True
        with self._lock:
            self._debounce_timer = timer
        timer.start()
