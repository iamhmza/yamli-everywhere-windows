"""
Floating Candidate Overlay and HUD Toast Notifications.
Rendered as non-activating, top-most Tkinter windows with queue-safe UI marshaling,
pre-allocated candidate pill widgets, UIA modern caret support, and multi-monitor clamping.
"""

import ctypes
import threading
import tkinter as tk
from typing import Callable, List, Optional, Tuple

from uia_utils import get_uia_caret_position
from win32_utils import (
    GUITHREADINFO,
    GWL_EXSTYLE,
    HWND_TOPMOST,
    POINT,
    RECT,
    SW_HIDE,
    SW_SHOWNOACTIVATE,
    SWP_NOACTIVATE,
    SWP_SHOWWINDOW,
    WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    get_monitor_work_area,
    user32,
)

MAX_PILLS = 6


def get_caret_position() -> Tuple[int, int]:
    """Retrieves current caret screen position (Win32 -> UIA -> cursor fallback)."""
    gui_info = GUITHREADINFO()
    gui_info.cbSize = ctypes.sizeof(GUITHREADINFO)

    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None) if hwnd else 0

    # 1. Standard Win32 GUI caret
    if tid and user32.GetGUIThreadInfo(tid, ctypes.byref(gui_info)):
        if gui_info.hwndCaret:
            pt = POINT(gui_info.rcCaret.left, gui_info.rcCaret.bottom)
            user32.ClientToScreen(gui_info.hwndCaret, ctypes.byref(pt))
            if pt.x != 0 or pt.y != 0:
                return pt.x, pt.y + 8

    # 2. Windows UI Automation caret (Chrome, Edge, Electron, Win11 Notepad)
    uia_pt = get_uia_caret_position()
    if uia_pt is not None:
        return uia_pt

    # 3. Cursor position within active window fallback
    rect = RECT()
    if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        cursor_pt = POINT()
        user32.GetCursorPos(ctypes.byref(cursor_pt))
        if rect.left <= cursor_pt.x <= rect.right and rect.top <= cursor_pt.y <= rect.bottom:
            return cursor_pt.x + 14, cursor_pt.y + 24
        return rect.left + 50, rect.bottom - 70

    cursor_pt = POINT()
    user32.GetCursorPos(ctypes.byref(cursor_pt))
    return cursor_pt.x + 14, cursor_pt.y + 24


class _TkMarshalMixin:
    """Safely marshals calls onto the Tkinter UI thread via a thread-safe queue callback."""

    def _init_marshal(
        self, master: tk.Tk, tk_dispatch: Optional[Callable[[Callable[[], None]], None]]
    ) -> None:
        self.master = master
        self._tk_thread_id = threading.get_ident()
        self._tk_dispatch = tk_dispatch

    def _run_on_tk(self, fn: Callable[[], None]) -> None:
        if threading.get_ident() == self._tk_thread_id:
            fn()
        elif self._tk_dispatch is not None:
            self._tk_dispatch(fn)
        else:
            try:
                self.master.after(0, fn)
            except Exception:
                pass


class CandidateOverlay(_TkMarshalMixin):
    def __init__(
        self,
        master: tk.Tk,
        theme: str = "dark",
        tk_dispatch: Optional[Callable[[Callable[[], None]], None]] = None,
    ):
        self._init_marshal(master, tk_dispatch)
        self.theme = theme
        self.window = tk.Toplevel(master)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.update_idletasks()

        self.hwnd = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        self._apply_no_activate()
        user32.ShowWindow(self.hwnd, SW_HIDE)

        self.current_candidates: List[str] = []
        self.current_word: str = ""
        self._pill_pool: List[Tuple[tk.Frame, tk.Label, tk.Label]] = []
        self._build_ui()

    def get_hwnd(self) -> int:
        return self.hwnd

    def _apply_no_activate(self):
        try:
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                self.hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            )
        except Exception:
            pass

    def _build_ui(self):
        bg = "#0b0f19" if self.theme == "dark" else "#ffffff"

        self.frame = tk.Frame(
            self.window,
            bg=bg,
            highlightthickness=1.5,
            highlightbackground="#10b981",
            padx=10,
            pady=7,
        )
        self.frame.pack(fill="both", expand=True)

        self.word_label = tk.Label(
            self.frame, text="", font=("Segoe UI", 9, "bold"), fg="#38bdf8", bg=bg
        )
        self.word_label.pack(anchor="w", pady=(0, 3))

        self.pills_container = tk.Frame(self.frame, bg=bg)
        self.pills_container.pack(fill="x", pady=2)

        for idx in range(1, MAX_PILLS + 1):
            pill = tk.Frame(self.pills_container, padx=8, pady=4, highlightthickness=1)
            lbl_num = tk.Label(pill, text=f"{idx}.", font=("Segoe UI", 9, "bold"))
            lbl_num.pack(side="left", padx=(0, 4))
            lbl_text = tk.Label(pill, text="", font=("Segoe UI", 13, "bold"))
            lbl_text.pack(side="left")
            self._pill_pool.append((pill, lbl_num, lbl_text))

        self.hint_label = tk.Label(
            self.frame,
            text="Space: Accept #1  •  Alt+1-9: Select  •  Esc: Cancel",
            font=("Segoe UI", 8),
            fg="#64748b",
            bg=bg,
        )
        self.hint_label.pack(anchor="w", pady=(5, 0))

    def _render_pills(self, candidates: List[str]) -> None:
        is_dark = self.theme == "dark"
        for idx, (pill, lbl_num, lbl_text) in enumerate(self._pill_pool):
            if idx < len(candidates):
                is_first = idx == 0
                pill_bg = "#064e3b" if is_first else ("#1e293b" if is_dark else "#f1f5f9")
                pill_fg = "#6ee7b7" if is_first else ("#f8fafc" if is_dark else "#0f172a")
                border_c = "#10b981" if is_first else ("#334155" if is_dark else "#cbd5e1")
                num_fg = "#a7f3d0" if is_first else "#94a3b8"

                pill.config(bg=pill_bg, highlightbackground=border_c)
                lbl_num.config(fg=num_fg, bg=pill_bg)
                lbl_text.config(text=candidates[idx], fg=pill_fg, bg=pill_bg)
                pill.pack(side="left", padx=3)
            else:
                pill.pack_forget()

    def set_theme(self, theme: str):
        self._run_on_tk(lambda: self._set_theme_impl(theme))

    def _set_theme_impl(self, theme: str):
        self.theme = theme
        bg = "#0b0f19" if self.theme == "dark" else "#ffffff"
        self.frame.config(bg=bg)
        self.word_label.config(bg=bg)
        self.pills_container.config(bg=bg)
        self.hint_label.config(bg=bg)
        if self.current_candidates:
            self._render_pills(self.current_candidates)

    def show_candidates(self, word: str, candidates: List[str]):
        cands_copy = list(candidates[:MAX_PILLS])
        self._run_on_tk(lambda: self._show_candidates_impl(word, cands_copy))

    def _show_candidates_impl(self, word: str, candidates: List[str]):
        if not word or not candidates:
            self._hide_impl()
            return

        self.current_word = word
        self.current_candidates = candidates

        self.word_label.config(text=f"Yamli: {word}")
        self._render_pills(candidates)

        self.window.update_idletasks()
        w = self.window.winfo_reqwidth()
        h = self.window.winfo_reqheight()

        x, y = get_caret_position()
        mon_left, mon_top, mon_right, mon_bottom = get_monitor_work_area(x, y)

        if x + w > mon_right - 12:
            x = mon_right - w - 12
        if y + h > mon_bottom - 12:
            y = y - h - 35

        final_x = max(mon_left + 8, x)
        final_y = max(mon_top + 8, y)

        self.window.geometry(f"{w}x{h}+{final_x}+{final_y}")
        user32.SetWindowPos(
            self.hwnd, HWND_TOPMOST, final_x, final_y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW
        )
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def hide(self):
        self._run_on_tk(self._hide_impl)

    def _hide_impl(self):
        self.current_candidates = []
        self.current_word = ""
        user32.ShowWindow(self.hwnd, SW_HIDE)


class HudToast(_TkMarshalMixin):
    """Floating HUD pill notification with queue-safe Tk marshaling and monitor centering."""

    def __init__(
        self,
        master: tk.Tk,
        tk_dispatch: Optional[Callable[[Callable[[], None]], None]] = None,
    ):
        self._init_marshal(master, tk_dispatch)
        self.window = tk.Toplevel(master)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.update_idletasks()

        self.hwnd = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        self._apply_no_activate()
        user32.ShowWindow(self.hwnd, SW_HIDE)

        self._hide_timer = None

        self.frame = tk.Frame(
            self.window,
            bg="#0b0f19",
            highlightthickness=1.5,
            highlightbackground="#10b981",
            padx=18,
            pady=9,
        )
        self.frame.pack(fill="both", expand=True)

        self.label = tk.Label(
            self.frame, text="", font=("Segoe UI", 11, "bold"), fg="#ffffff", bg="#0b0f19"
        )
        self.label.pack(side="left")

    def get_hwnd(self) -> int:
        return self.hwnd

    def _apply_no_activate(self):
        try:
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                self.hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            )
        except Exception:
            pass

    def show(self, text: str, is_active: bool = True):
        self._run_on_tk(lambda: self._show_impl(text, is_active))

    def _active_monitor_work_area(self) -> Tuple[int, int, int, int]:
        hwnd = user32.GetForegroundWindow()
        rect = RECT()
        if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            cx = (rect.left + rect.right) // 2
            cy = (rect.top + rect.bottom) // 2
            return get_monitor_work_area(cx, cy)
        cursor_pt = POINT()
        user32.GetCursorPos(ctypes.byref(cursor_pt))
        return get_monitor_work_area(cursor_pt.x, cursor_pt.y)

    def _show_impl(self, text: str, is_active: bool):
        accent = "#10b981" if is_active else "#64748b"
        self.frame.config(highlightbackground=accent)
        self.label.config(text=text)

        self.window.update_idletasks()
        w = self.window.winfo_reqwidth()
        h = self.window.winfo_reqheight()

        mon_left, mon_top, mon_right, _ = self._active_monitor_work_area()
        x = mon_left + max(0, (mon_right - mon_left - w) // 2)
        y = mon_top + 48

        self.window.geometry(f"{w}x{h}+{x}+{y}")
        user32.SetWindowPos(
            self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW
        )
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

        if self._hide_timer:
            self.master.after_cancel(self._hide_timer)
        self._hide_timer = self.master.after(1400, lambda: user32.ShowWindow(self.hwnd, SW_HIDE))

    def hide(self):
        self._run_on_tk(lambda: user32.ShowWindow(self.hwnd, SW_HIDE))
