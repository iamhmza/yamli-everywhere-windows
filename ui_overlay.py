"""
Floating Candidate Overlay and HUD Toast Notifications.
Rendered as non-activating, top-most Tkinter windows with modern dark/light glass design.
"""

import tkinter as tk
import ctypes
from ctypes import wintypes
from typing import List, Optional

user32 = ctypes.windll.user32

# Win32 Constants
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_HIDEWINDOW = 0x0080
SW_SHOWNOACTIVATE = 4
SW_HIDE = 0
HWND_TOPMOST = -1

class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]

class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("flags", ctypes.c_ulong),
        ("hwndActive", ctypes.c_void_p),
        ("hwndFocus", ctypes.c_void_p),
        ("hwndCapture", ctypes.c_void_p),
        ("hwndMenuOwner", ctypes.c_void_p),
        ("hwndMoveSize", ctypes.c_void_p),
        ("hwndCaret", ctypes.c_void_p),
        ("rcCaret", RECT),
    ]

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_caret_position() -> (int, int):
    """Retrieves current caret screen position with intelligent mouse/window fallbacks."""
    gui_info = GUITHREADINFO()
    gui_info.cbSize = ctypes.sizeof(GUITHREADINFO)
    
    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    
    # 1. Try standard GUI caret
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gui_info)):
        if gui_info.hwndCaret:
            pt = POINT(gui_info.rcCaret.left, gui_info.rcCaret.bottom)
            user32.ClientToScreen(gui_info.hwndCaret, ctypes.byref(pt))
            if pt.x > 0 and pt.y > 0:
                return pt.x, pt.y + 8
                
    # 2. Try cursor position within active window
    rect = RECT()
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        cursor_pt = POINT()
        user32.GetCursorPos(ctypes.byref(cursor_pt))
        if rect.left <= cursor_pt.x <= rect.right and rect.top <= cursor_pt.y <= rect.bottom:
            return cursor_pt.x + 14, cursor_pt.y + 24
        # Fallback to bottom-left of active window
        return rect.left + 50, rect.bottom - 70

    cursor_pt = POINT()
    user32.GetCursorPos(ctypes.byref(cursor_pt))
    return cursor_pt.x + 14, cursor_pt.y + 24


class CandidateOverlay:
    def __init__(self, master: tk.Tk, theme: str = "dark"):
        self.master = master
        self.theme = theme
        self.window = tk.Toplevel(master)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.update_idletasks()
        
        self.hwnd = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        self._apply_no_activate()

        # Hide initially via Win32 so it doesn't take focus
        user32.ShowWindow(self.hwnd, SW_HIDE)

        self.current_candidates: List[str] = []
        self.current_word: str = ""
        self._build_ui()

    def get_hwnd(self) -> int:
        return self.hwnd

    def _apply_no_activate(self):
        try:
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        except Exception:
            pass

    def _build_ui(self):
        bg = "#0b0f19" if self.theme == "dark" else "#ffffff"
        fg = "#f8fafc" if self.theme == "dark" else "#0b0f19"
        border_col = "#1e293b" if self.theme == "dark" else "#e2e8f0"
        
        self.frame = tk.Frame(self.window, bg=bg, highlightthickness=1.5, highlightbackground="#10b981", padx=10, pady=7)
        self.frame.pack(fill="both", expand=True)

        # Header / Typed word label
        self.word_label = tk.Label(self.frame, text="", font=("Segoe UI", 9, "bold"), fg="#38bdf8", bg=bg)
        self.word_label.pack(anchor="w", pady=(0, 3))

        # Horizontal candidate pills container
        self.pills_container = tk.Frame(self.frame, bg=bg)
        self.pills_container.pack(fill="x", pady=2)

        # Hint footer
        self.hint_label = tk.Label(
            self.frame,
            text="Space: Accept #1  •  Alt+1-9: Select  •  Esc: Cancel",
            font=("Segoe UI", 8),
            fg="#64748b",
            bg=bg
        )
        self.hint_label.pack(anchor="w", pady=(5, 0))

    def set_theme(self, theme: str):
        self.theme = theme
        bg = "#0b0f19" if self.theme == "dark" else "#ffffff"
        fg = "#f8fafc" if self.theme == "dark" else "#0b0f19"
        
        self.frame.config(bg=bg)
        self.word_label.config(bg=bg)
        self.pills_container.config(bg=bg)
        self.hint_label.config(bg=bg)

    def show_candidates(self, word: str, candidates: List[str]):
        if not word or not candidates:
            self.hide()
            return

        self.current_word = word
        self.current_candidates = candidates[:6]

        self.word_label.config(text=f"Yamli: {word}")

        # Clear existing pills
        for child in self.pills_container.winfo_children():
            child.destroy()

        is_dark = (self.theme == "dark")
        
        for idx, cand in enumerate(self.current_candidates, 1):
            is_first = (idx == 1)
            pill_bg = "#064e3b" if is_first else ("#1e293b" if is_dark else "#f1f5f9")
            pill_fg = "#6ee7b7" if is_first else ("#f8fafc" if is_dark else "#0f172a")
            border_c = "#10b981" if is_first else ("#334155" if is_dark else "#cbd5e1")
            num_fg = "#a7f3d0" if is_first else "#94a3b8"

            pill = tk.Frame(
                self.pills_container,
                bg=pill_bg,
                padx=8,
                pady=4,
                highlightthickness=1,
                highlightbackground=border_c
            )
            pill.pack(side="left", padx=3)

            lbl_num = tk.Label(pill, text=f"{idx}.", font=("Segoe UI", 9, "bold"), fg=num_fg, bg=pill_bg)
            lbl_num.pack(side="left", padx=(0, 4))

            lbl_text = tk.Label(pill, text=cand, font=("Segoe UI", 13, "bold"), fg=pill_fg, bg=pill_bg)
            lbl_text.pack(side="left")

        self.window.update_idletasks()
        w = self.window.winfo_reqwidth()
        h = self.window.winfo_reqheight()

        x, y = get_caret_position()
        
        # Ensure stays within screen bounds
        sw = self.window.winfo_screenwidth()
        sh = self.window.winfo_screenheight()
        if x + w > sw - 20:
            x = sw - w - 20
        if y + h > sh - 40:
            y = y - h - 35

        final_x = max(10, x)
        final_y = max(10, y)

        self.window.geometry(f"{w}x{h}+{final_x}+{final_y}")
        
        # Show via Win32 without stealing focus
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, final_x, final_y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def hide(self):
        self.current_candidates = []
        self.current_word = ""
        user32.ShowWindow(self.hwnd, SW_HIDE)


class HudToast:
    """Floating modern HUD pill notification that fades in and out when status changes."""
    def __init__(self, master: tk.Tk):
        self.master = master
        self.window = tk.Toplevel(master)
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.window.update_idletasks()

        self.hwnd = user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        self._apply_no_activate()
        user32.ShowWindow(self.hwnd, SW_HIDE)

        self._hide_timer = None

        self.frame = tk.Frame(self.window, bg="#0b0f19", highlightthickness=1.5, highlightbackground="#10b981", padx=18, pady=9)
        self.frame.pack(fill="both", expand=True)

        self.label = tk.Label(self.frame, text="", font=("Segoe UI", 11, "bold"), fg="#ffffff", bg="#0b0f19")
        self.label.pack(side="left")

    def get_hwnd(self) -> int:
        return self.hwnd

    def _apply_no_activate(self):
        try:
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        except Exception:
            pass

    def show(self, text: str, is_active: bool = True):
        accent = "#10b981" if is_active else "#64748b"
        self.frame.config(highlightbackground=accent)
        self.label.config(text=text)

        self.window.update_idletasks()
        w = self.window.winfo_reqwidth()
        h = self.window.winfo_reqheight()

        sw = self.window.winfo_screenwidth()
        x = (sw - w) // 2
        y = 50

        self.window.geometry(f"{w}x{h}+{x}+{y}")
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

        if self._hide_timer:
            self.master.after_cancel(self._hide_timer)
        self._hide_timer = self.master.after(1400, lambda: user32.ShowWindow(self.hwnd, SW_HIDE))
