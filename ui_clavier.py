"""
Full "Clavier Arabe" Pop-up Window - Modern Obsidian / Fluent Design.
Matches the official Yamli Everywhere UI mockup:
- Custom modern titlebar with brand badge, version tag, and window controls
- Toolbar with Online engine status, font size pill (A- 15 A+), theme toggle, and guide/settings links
- Action row: "Paste into App [Ctrl+V]", "Copy", "Clear"
- Dual-card editor: Franco/Arabizi input with instant conversion to elegant RTL Arabic
- Middle divider with [SPACE] CONVERTED TO ARABIC badge
- Card footer with inline Arabizi cheatsheet and live character/word statistics
- Bottom status bar with keycap shortcut indicators
"""

import tkinter as tk
from tkinter import ttk, messagebox
import ctypes
from ctypes import wintypes
import time
import threading
import re
from typing import Optional, Callable
from engine import YamliEngine
from config import config, APP_VERSION

user32 = ctypes.windll.user32

def refine_arabic_punctuation(text: str) -> str:
    """Replaces English punctuation with Arabic counterparts in converted output."""
    return text.replace("?", "؟").replace(",", "،").replace(";", "؛")


class ClavierArabeWindow:
    def __init__(
        self,
        master: tk.Tk,
        engine: YamliEngine,
        on_open_settings_callback: Optional[Callable[[], None]] = None,
        on_theme_changed_callback: Optional[Callable[[str], None]] = None
    ):
        self.master = master
        self.engine = engine
        self.on_open_settings_callback = on_open_settings_callback
        self.on_theme_changed_callback = on_theme_changed_callback

        self.window = tk.Toplevel(master)
        self.window.title(f"Yamli - Clavier Arabe v{APP_VERSION}")
        self.window.geometry("1000x720")
        self.window.minsize(780, 560)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.window.withdraw()

        # Frameless modern styling with custom titlebar
        self.window.overrideredirect(True)

        self.theme = config.get("theme", "dark")
        self.font_size = config.get("clavier_font_size", 15)
        self.last_external_hwnd = 0

        # Window drag & resize state
        self._drag_x = 0
        self._drag_y = 0
        self._is_maximized = False
        self._prev_geom = "1000x720+150+100"
        self._resize_x = 0
        self._resize_y = 0
        self._resize_w = 0
        self._resize_h = 0

        # Typing conversion debounce timer
        self._sync_job = None
        self._is_updating = False

        self._build_ui()
        self.apply_theme()
        self._bind_events()

    def get_hwnd(self) -> int:
        try:
            return user32.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        except Exception:
            return 0

    def show(self, previous_hwnd: int = 0):
        if previous_hwnd:
            self.last_external_hwnd = previous_hwnd
        else:
            cur = user32.GetForegroundWindow()
            if cur != self.get_hwnd():
                self.last_external_hwnd = cur

        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        self.franco_text.focus_set()

    def hide(self):
        self.window.withdraw()

    def _build_ui(self):
        # Outer border frame for crisp boundary on any wallpaper
        self.outer_frame = tk.Frame(self.window, highlightthickness=1)
        self.outer_frame.pack(fill="both", expand=True)

        # ---------------------------------------------------------------------
        # 1. Custom Title Bar
        # ---------------------------------------------------------------------
        self.title_bar = tk.Frame(self.outer_frame, height=42)
        self.title_bar.pack(fill="x", padx=16, pady=(10, 4))
        self.title_bar.pack_propagate(False)

        # Left brand group
        self.brand_frame = tk.Frame(self.title_bar)
        self.brand_frame.pack(side="left")

        # Green icon badge
        self.icon_badge = tk.Label(
            self.brand_frame,
            text="ع",
            font=("Segoe UI", 12, "bold"),
            fg="#ffffff",
            bg="#10b981",
            padx=7,
            pady=2
        )
        self.icon_badge.pack(side="left", padx=(0, 8))

        self.title_label = tk.Label(
            self.brand_frame,
            text="Yamli",
            font=("Segoe UI", 12, "bold")
        )
        self.title_label.pack(side="left", padx=(0, 6))

        self.subtitle_label = tk.Label(
            self.brand_frame,
            text="Clavier Arabe",
            font=("Segoe UI", 10)
        )
        self.subtitle_label.pack(side="left", padx=(0, 10))

        self.version_badge = tk.Label(
            self.brand_frame,
            text=f"v{APP_VERSION}",
            font=("Consolas", 8),
            padx=7,
            pady=1,
            highlightthickness=1
        )
        self.version_badge.pack(side="left")

        # Right window control buttons
        self.ctrl_frame = tk.Frame(self.title_bar)
        self.ctrl_frame.pack(side="right")

        self.btn_min = tk.Label(self.ctrl_frame, text="—", font=("Segoe UI", 10), padx=9, pady=4, cursor="hand2")
        self.btn_min.pack(side="left", padx=2)
        self.btn_min.bind("<Button-1>", lambda e: self.window.withdraw())

        self.btn_max = tk.Label(self.ctrl_frame, text="□", font=("Segoe UI", 11), padx=9, pady=4, cursor="hand2")
        self.btn_max.pack(side="left", padx=2)
        self.btn_max.bind("<Button-1>", lambda e: self._toggle_maximize())

        self.btn_close = tk.Label(self.ctrl_frame, text="✕", font=("Segoe UI", 11), padx=9, pady=4, cursor="hand2")
        self.btn_close.pack(side="left", padx=2)
        self.btn_close.bind("<Button-1>", lambda e: self.hide())

        # Title bar drag handlers
        for widget in [self.title_bar, self.brand_frame, self.title_label, self.subtitle_label, self.version_badge]:
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._do_drag)
            widget.bind("<Double-Button-1>", lambda e: self._toggle_maximize())

        # ---------------------------------------------------------------------
        # 2. Sub-Header Toolbar
        # ---------------------------------------------------------------------
        self.toolbar = tk.Frame(self.outer_frame)
        self.toolbar.pack(fill="x", padx=16, pady=(4, 12))

        # Left Toolbar Group
        self.tb_left = tk.Frame(self.toolbar)
        self.tb_left.pack(side="left")

        # Online Engine Pill
        self.online_pill = tk.Frame(self.tb_left, highlightthickness=1, padx=10, pady=4)
        self.online_pill.pack(side="left", padx=(0, 10))

        self.online_dot = tk.Label(self.online_pill, text="●", font=("Segoe UI", 8), fg="#10b981")
        self.online_dot.pack(side="left", padx=(0, 5))

        self.online_text = tk.Label(self.online_pill, text="Online Engine", font=("Segoe UI", 9, "bold"), fg="#10b981")
        self.online_text.pack(side="left")

        # Vertical Divider
        self.tb_sep = tk.Label(self.tb_left, text="|", font=("Segoe UI", 10))
        self.tb_sep.pack(side="left", padx=4)

        # Font Size Pill (A-  15  A+)
        self.font_pill = tk.Frame(self.tb_left, highlightthickness=1, padx=3, pady=2)
        self.font_pill.pack(side="left", padx=(6, 10))

        self.btn_font_minus = tk.Label(self.font_pill, text="A-", font=("Segoe UI", 9, "bold"), padx=6, cursor="hand2")
        self.btn_font_minus.pack(side="left")
        self.btn_font_minus.bind("<Button-1>", lambda e: self.decrease_font())

        self.lbl_font_size = tk.Label(self.font_pill, text=str(self.font_size), font=("Segoe UI", 9, "bold"), padx=6)
        self.lbl_font_size.pack(side="left")

        self.btn_font_plus = tk.Label(self.font_pill, text="A+", font=("Segoe UI", 9, "bold"), padx=6, cursor="hand2")
        self.btn_font_plus.pack(side="left")
        self.btn_font_plus.bind("<Button-1>", lambda e: self.increase_font())

        # Theme Pill
        self.theme_pill = tk.Frame(self.tb_left, highlightthickness=1, padx=8, pady=4, cursor="hand2")
        self.theme_pill.pack(side="left")
        self.theme_icon = tk.Label(self.theme_pill, text="🌙", font=("Segoe UI", 9))
        self.theme_icon.pack()
        self.theme_pill.bind("<Button-1>", lambda e: self.toggle_theme())
        self.theme_icon.bind("<Button-1>", lambda e: self.toggle_theme())

        # Right Toolbar Group
        self.tb_right = tk.Frame(self.toolbar)
        self.tb_right.pack(side="right")

        self.btn_settings = tk.Label(
            self.tb_right,
            text="⌨  Shortcuts & Settings",
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
            cursor="hand2"
        )
        self.btn_settings.pack(side="left", padx=4)
        self.btn_settings.bind("<Button-1>", lambda e: self._open_settings())

        self.btn_guide = tk.Label(
            self.tb_right,
            text="📖  Arabizi Guide",
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
            cursor="hand2"
        )
        self.btn_guide.pack(side="left", padx=4)
        self.btn_guide.bind("<Button-1>", lambda e: self.show_cheatsheet())

        # ---------------------------------------------------------------------
        # 3. Action Buttons Row
        # ---------------------------------------------------------------------
        self.action_row = tk.Frame(self.outer_frame)
        self.action_row.pack(fill="x", padx=16, pady=(0, 14))

        # Primary: Paste into App
        self.paste_btn = tk.Frame(self.action_row, bg="#10b981", padx=14, pady=6, cursor="hand2")
        self.paste_btn.pack(side="left", padx=(0, 10))

        self.paste_text_lbl = tk.Label(
            self.paste_btn,
            text="⚡  Paste into App  لصق في التطبيق",
            font=("Segoe UI", 10, "bold"),
            fg="#ffffff",
            bg="#10b981"
        )
        self.paste_text_lbl.pack(side="left", padx=(0, 10))

        self.paste_key_badge = tk.Label(
            self.paste_btn,
            text="Ctrl+V",
            font=("Segoe UI", 8, "bold"),
            fg="#064e3b",
            bg="#34d399",
            padx=6,
            pady=1
        )
        self.paste_key_badge.pack(side="left")

        for w in [self.paste_btn, self.paste_text_lbl, self.paste_key_badge]:
            w.bind("<Button-1>", lambda e: self.paste_to_active_app())
            w.bind("<Enter>", lambda e: self._hover_paste(True))
            w.bind("<Leave>", lambda e: self._hover_paste(False))

        # Copy Button
        self.copy_btn = tk.Frame(self.action_row, highlightthickness=1, padx=14, pady=6, cursor="hand2")
        self.copy_btn.pack(side="left", padx=4)

        self.copy_text_lbl = tk.Label(self.copy_btn, text="📋  Copy  نسخ", font=("Segoe UI", 9, "bold"))
        self.copy_text_lbl.pack()

        for w in [self.copy_btn, self.copy_text_lbl]:
            w.bind("<Button-1>", lambda e: self.copy_to_clipboard())
            w.bind("<Enter>", lambda e: self._hover_button(self.copy_btn, True))
            w.bind("<Leave>", lambda e: self._hover_button(self.copy_btn, False))

        # Clear Button
        self.clear_btn = tk.Frame(self.action_row, highlightthickness=1, padx=14, pady=6, cursor="hand2")
        self.clear_btn.pack(side="left", padx=4)

        self.clear_text_lbl = tk.Label(self.clear_btn, text="🗑  Clear  مسح", font=("Segoe UI", 9, "bold"))
        self.clear_text_lbl.pack()

        for w in [self.clear_btn, self.clear_text_lbl]:
            w.bind("<Button-1>", lambda e: self.clear_text())
            w.bind("<Enter>", lambda e: self._hover_button(self.clear_btn, True))
            w.bind("<Leave>", lambda e: self._hover_button(self.clear_btn, False))

        # ---------------------------------------------------------------------
        # 4. Hint Row above Main Card
        # ---------------------------------------------------------------------
        self.hint_row = tk.Frame(self.outer_frame)
        self.hint_row.pack(fill="x", padx=16, pady=(0, 6))

        self.hint_left = tk.Label(
            self.hint_row,
            text="⌨  Type franco & press Space",
            font=("Segoe UI", 9)
        )
        self.hint_left.pack(side="left")

        self.hint_right = tk.Label(
            self.hint_row,
            text="اكتب بالفرانكو واضغط مسافة",
            font=("Segoe UI", 9)
        )
        self.hint_right.pack(side="right")

        # ---------------------------------------------------------------------
        # 5. The Main Dual Card
        # ---------------------------------------------------------------------
        self.card = tk.Frame(self.outer_frame, highlightthickness=1)
        self.card.pack(fill="both", expand=True, padx=16, pady=(0, 6))

        # Upper Zone: Franco (Arabizi) Input
        self.franco_text = tk.Text(
            self.card,
            wrap="word",
            font=("Consolas", max(11, self.font_size - 1)),
            padx=18,
            pady=14,
            relief="flat",
            borderwidth=0,
            height=4
        )
        self.franco_text.pack(fill="x")

        # Middle Divider with embedded [ ␣ SPACE ] CONVERTED TO ARABIC badge
        self.divider_frame = tk.Frame(self.card, height=30)
        self.divider_frame.pack(fill="x", padx=16)
        self.divider_frame.pack_propagate(False)

        self.divider_canvas = tk.Canvas(self.divider_frame, height=30, highlightthickness=0)
        self.divider_canvas.pack(fill="both", expand=True)

        # Lower Zone: Arabic Live Output Area
        self.arabic_container = tk.Frame(self.card)
        self.arabic_container.pack(fill="both", expand=True, padx=16, pady=(4, 0))

        self.arabic_text = tk.Text(
            self.arabic_container,
            wrap="word",
            font=("Segoe UI", max(16, self.font_size + 4)),
            padx=18,
            pady=10,
            relief="flat",
            borderwidth=0
        )
        self.arabic_text.tag_configure("rtl", justify="right")
        self.arabic_text.pack(side="left", fill="both", expand=True)

        # Right accent vertical line
        self.arabic_accent_bar = tk.Frame(self.arabic_container, width=2)
        self.arabic_accent_bar.pack(side="right", fill="y", padx=(6, 0), pady=8)

        # Lower-Right badge inside Arabic zone: [Space] converts the last word in place
        self.badge_row = tk.Frame(self.card)
        self.badge_row.pack(fill="x", padx=18, pady=(0, 6))

        self.badge_box = tk.Frame(self.badge_row)
        self.badge_box.pack(side="right")

        self.badge_key_lbl = tk.Label(
            self.badge_box,
            text="Space",
            font=("Segoe UI", 7, "bold"),
            padx=5,
            pady=1,
            highlightthickness=1
        )
        self.badge_key_lbl.pack(side="left", padx=(0, 5))

        self.badge_hint_lbl = tk.Label(
            self.badge_box,
            text="converts the last word in place",
            font=("Segoe UI", 8)
        )
        self.badge_hint_lbl.pack(side="left")

        # Card Footer: Inline Cheatsheet + Live Stats
        self.card_footer = tk.Frame(self.card, highlightthickness=1, padx=16, pady=8)
        self.card_footer.pack(fill="x", side="bottom")

        # Left cheatsheet
        self.cs_left = tk.Frame(self.card_footer)
        self.cs_left.pack(side="left")

        self.cheats_widgets = []
        for num, ar in [("3", "ع"), ("7", "ح"), ("2", "ء"), ("9", "ص"), ("5", "خ")]:
            lbl_n = tk.Label(self.cs_left, text=f"{num} = ", font=("Segoe UI", 9))
            lbl_n.pack(side="left")
            lbl_a = tk.Label(self.cs_left, text=f"{ar}    ", font=("Segoe UI", 9, "bold"))
            lbl_a.pack(side="left")
            self.cheats_widgets.append((lbl_n, lbl_a))

        # Right statistics
        self.stats_lbl = tk.Label(
            self.card_footer,
            text="0 characters  ·  0 words    |    🗲 RTL auto",
            font=("Segoe UI", 9)
        )
        self.stats_lbl.pack(side="right")

        # ---------------------------------------------------------------------
        # 6. Bottom Window Status Bar
        # ---------------------------------------------------------------------
        self.status_bar = tk.Frame(self.outer_frame, height=30)
        self.status_bar.pack(fill="x", padx=16, pady=(4, 8))

        # Left status text
        self.sb_left = tk.Frame(self.status_bar)
        self.sb_left.pack(side="left")

        self.sb_dot = tk.Label(self.sb_left, text="● Online", font=("Segoe UI", 8, "bold"), fg="#10b981")
        self.sb_dot.pack(side="left", padx=(0, 6))

        self.sb_text = tk.Label(self.sb_left, text=f"|  v{APP_VERSION}  |  Yamli Windows · Clavier Arabe", font=("Segoe UI", 8))
        self.sb_text.pack(side="left")

        # Right shortcut hints
        self.sb_right = tk.Frame(self.status_bar)
        self.sb_right.pack(side="right")

        self.shortcut_badges = []
        for k, action in [("Space", "Convert"), ("Ctrl+V", "Paste"), ("Esc", "Clear")]:
            lbl_k = tk.Label(self.sb_right, text=k, font=("Segoe UI", 8, "bold"), padx=5, pady=1, highlightthickness=1)
            lbl_k.pack(side="left", padx=(4, 3))
            lbl_act = tk.Label(self.sb_right, text=action, font=("Segoe UI", 8))
            lbl_act.pack(side="left", padx=(0, 6))
            self.shortcut_badges.append((lbl_k, lbl_act))

        # Bottom-right resize grip
        self.grip = tk.Canvas(self.outer_frame, width=16, height=16, highlightthickness=0, cursor="size_nw_se")
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._do_resize)

        # Initial demo sample text matching screenshot
        sample_franco = (
            "3afak, wach ymken t2akked liya l'ijtima3 dyal ghedda?\n"
            "bghit n3ref wach nta mwaf9 wla la,\n"
            "7it l'ordre dyal l'equipe mazal ma wselnach"
        )
        sample_arabic = (
            "عفاك، واش يمكن تأكد لي الاجتماع ديال غدا؟\n"
            "بغيت نعرف واش نتا موافق ولا لا،\n"
            "حيت الأوردر ديال الفريق مازال ما وصلناش."
        )
        self.franco_text.insert("1.0", sample_franco)
        self.arabic_text.insert("1.0", sample_arabic, "rtl")
        self._update_stats()

    def _bind_events(self):
        # Typing events
        self.franco_text.bind("<KeyRelease>", self._on_franco_key_release)
        self.franco_text.bind("<space>", self._on_franco_space)
        self.arabic_text.bind("<KeyRelease>", lambda e: self._update_stats())

        # Global window shortcuts inside the workspace
        self.window.bind("<Control-Return>", lambda e: self.paste_to_active_app())
        self.window.bind("<Control-v>", lambda e: self.paste_to_active_app() if e.state & 0x4 else None)
        self.window.bind("<Escape>", lambda e: self.clear_text())

    def _start_drag(self, event):
        self._drag_x = event.x_root
        self._drag_y = event.y_root

    def _do_drag(self, event):
        if self._is_maximized:
            self._toggle_maximize()
        dx = event.x_root - self._drag_x
        dy = event.y_root - self._drag_y
        new_x = self.window.winfo_x() + dx
        new_y = self.window.winfo_y() + dy
        self.window.geometry(f"+{new_x}+{new_y}")
        self._drag_x = event.x_root
        self._drag_y = event.y_root

    def _toggle_maximize(self):
        if not self._is_maximized:
            self._prev_geom = self.window.geometry()
            sw = self.window.winfo_screenwidth()
            sh = self.window.winfo_screenheight() - 40
            self.window.geometry(f"{sw}x{sh}+0+0")
            self._is_maximized = True
            self.btn_max.config(text="❐")
        else:
            self.window.geometry(self._prev_geom)
            self._is_maximized = False
            self.btn_max.config(text="□")

    def _start_resize(self, event):
        self._resize_x = event.x_root
        self._resize_y = event.y_root
        self._resize_w = self.window.winfo_width()
        self._resize_h = self.window.winfo_height()

    def _do_resize(self, event):
        dx = event.x_root - self._resize_x
        dy = event.y_root - self._resize_y
        nw = max(780, self._resize_w + dx)
        nh = max(540, self._resize_h + dy)
        self.window.geometry(f"{nw}x{nh}")

    def _on_franco_key_release(self, event):
        if event.keysym in ("Escape", "Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R"):
            return

        # Debounced full-text sync
        if self._sync_job:
            self.window.after_cancel(self._sync_job)
        self._sync_job = self.window.after(350, self._transliterate_full_franco)

    def _on_franco_space(self, event):
        # Immediate sync on Space
        if self._sync_job:
            self.window.after_cancel(self._sync_job)
        self.window.after(20, self._transliterate_full_franco)

    def _transliterate_full_franco(self):
        if self._is_updating:
            return

        text = self.franco_text.get("1.0", tk.END).strip()
        if not text:
            self.arabic_text.delete("1.0", tk.END)
            self._update_stats()
            return

        def _worker():
            arabic_res = self.engine.transliterate_text_block(text)
            refined = refine_arabic_punctuation(arabic_res)
            self.window.after(0, lambda: self._apply_arabic_result(refined))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_arabic_result(self, result: str):
        self._is_updating = True
        self.arabic_text.delete("1.0", tk.END)
        self.arabic_text.insert("1.0", result, "rtl")
        self._update_stats()
        self._is_updating = False

    def _update_stats(self):
        ar_content = self.arabic_text.get("1.0", tk.END).strip()
        char_count = len(ar_content)
        words = len(ar_content.split()) if ar_content else 0
        self.stats_lbl.config(text=f"{char_count} characters  ·  {words} words    |    🗲 RTL auto")

    def _draw_divider(self, is_dark: bool):
        self.divider_canvas.delete("all")
        line_color = "#132230" if is_dark else "#e2e8f0"
        badge_bg = "#0c1724" if is_dark else "#f1f5f9"
        badge_border = "#10b981" if is_dark else "#059669"
        badge_fg = "#34d399" if is_dark else "#065f46"
        label_fg = "#5eead4" if is_dark else "#0d9488"
        fill_behind = "#080d14" if is_dark else "#ffffff"

        self.divider_canvas.create_line(0, 15, 2500, 15, fill=line_color, width=1)
        self.divider_canvas.create_rectangle(10, 3, 76, 27, fill=badge_bg, outline=badge_border, width=1)
        self.divider_canvas.create_text(43, 15, text="␣ SPACE", fill=badge_fg, font=("Segoe UI", 8, "bold"))

        self.divider_canvas.create_rectangle(84, 3, 240, 27, fill=fill_behind, outline="", width=0)
        self.divider_canvas.create_text(162, 15, text="CONVERTED TO ARABIC", fill=label_fg, font=("Segoe UI", 8, "bold"))

    def _draw_grip(self, is_dark: bool):
        self.grip.delete("all")
        bg = "#06090e" if is_dark else "#f1f5f9"
        dot_c = "#334155" if is_dark else "#94a3b8"
        self.grip.config(bg=bg)
        self.grip.create_line(12, 16, 16, 12, fill=dot_c, width=1.5)
        self.grip.create_line(8, 16, 16, 8, fill=dot_c, width=1.5)
        self.grip.create_line(4, 16, 16, 4, fill=dot_c, width=1.5)

    def apply_theme(self):
        is_dark = (self.theme == "dark")

        # Palette
        bg_win = "#06090e" if is_dark else "#f1f5f9"
        bg_card = "#080d14" if is_dark else "#ffffff"
        border_col = "#132230" if is_dark else "#cbd5e1"
        border_win = "#1e293b" if is_dark else "#94a3b8"
        fg_pri = "#f8fafc" if is_dark else "#0f172a"
        fg_muted = "#64748b" if is_dark else "#64748b"
        fg_sub = "#94a3b8" if is_dark else "#475569"
        btn_bg = "#0d1520" if is_dark else "#f8fafc"
        pill_bg = "#081018" if is_dark else "#f8fafc"

        # Window root & frame
        self.window.config(bg=bg_win)
        self.outer_frame.config(bg=bg_win, highlightbackground=border_win)

        # Title bar
        self.title_bar.config(bg=bg_win)
        self.brand_frame.config(bg=bg_win)
        self.title_label.config(bg=bg_win, fg=fg_pri)
        self.subtitle_label.config(bg=bg_win, fg=fg_muted)
        self.version_badge.config(bg="#0d1520" if is_dark else "#e2e8f0", fg=fg_sub, highlightbackground=border_col)
        self.ctrl_frame.config(bg=bg_win)

        for b in [self.btn_min, self.btn_max, self.btn_close]:
            b.config(bg=bg_win, fg=fg_sub)

        # Toolbar
        self.toolbar.config(bg=bg_win)
        self.tb_left.config(bg=bg_win)
        self.online_pill.config(bg=pill_bg, highlightbackground="#132333" if is_dark else "#cbd5e1")
        self.online_dot.config(bg=pill_bg)
        self.online_text.config(bg=pill_bg)
        self.tb_sep.config(bg=bg_win, fg=border_col)
        self.font_pill.config(bg=pill_bg, highlightbackground=border_col)
        self.btn_font_minus.config(bg=pill_bg, fg=fg_sub)
        self.lbl_font_size.config(bg=pill_bg, fg=fg_pri)
        self.btn_font_plus.config(bg=pill_bg, fg=fg_sub)
        self.theme_pill.config(bg=pill_bg, highlightbackground=border_col)
        self.theme_icon.config(bg=pill_bg, fg=fg_pri, text="🌙" if is_dark else "☀️")
        self.tb_right.config(bg=bg_win)
        self.btn_settings.config(bg=bg_win, fg=fg_sub)
        self.btn_guide.config(bg=bg_win, fg=fg_sub)

        # Action Buttons
        self.action_row.config(bg=bg_win)
        self.copy_btn.config(bg=btn_bg, highlightbackground=border_col)
        self.copy_text_lbl.config(bg=btn_bg, fg=fg_pri)
        self.clear_btn.config(bg=btn_bg, highlightbackground=border_col)
        self.clear_text_lbl.config(bg=btn_bg, fg=fg_pri)

        # Hint Row
        self.hint_row.config(bg=bg_win)
        self.hint_left.config(bg=bg_win, fg=fg_muted)
        self.hint_right.config(bg=bg_win, fg=fg_muted)

        # Main Card
        self.card.config(bg=bg_card, highlightbackground=border_col)
        self.franco_text.config(bg=bg_card, fg="#cbd5e1" if is_dark else "#334155", insertbackground="#38bdf8")
        self.divider_frame.config(bg=bg_card)
        self.divider_canvas.config(bg=bg_card)
        self.arabic_container.config(bg=bg_card)
        self.arabic_text.config(bg=bg_card, fg=fg_pri, insertbackground="#10b981")
        self.arabic_accent_bar.config(bg="#0d9488" if is_dark else "#059669")
        self.badge_row.config(bg=bg_card)
        self.badge_box.config(bg=bg_card)
        self.badge_key_lbl.config(bg="#111827" if is_dark else "#e2e8f0", fg=fg_sub, highlightbackground=border_col)
        self.badge_hint_lbl.config(bg=bg_card, fg=fg_muted)

        # Card Footer
        self.card_footer.config(bg=bg_card, highlightbackground=border_col)
        self.cs_left.config(bg=bg_card)
        for lbl_n, lbl_a in self.cheats_widgets:
            lbl_n.config(bg=bg_card, fg=fg_muted)
            lbl_a.config(bg=bg_card, fg=fg_pri)
        self.stats_lbl.config(bg=bg_card, fg=fg_muted)

        # Status Bar
        self.status_bar.config(bg=bg_win)
        self.sb_left.config(bg=bg_win)
        self.sb_dot.config(bg=bg_win)
        self.sb_text.config(bg=bg_win, fg=fg_muted)
        self.sb_right.config(bg=bg_win)
        for lbl_k, lbl_act in self.shortcut_badges:
            lbl_k.config(bg="#111827" if is_dark else "#e2e8f0", fg=fg_pri, highlightbackground=border_col)
            lbl_act.config(bg=bg_win, fg=fg_muted)

        self._draw_divider(is_dark)
        self._draw_grip(is_dark)

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        config.set("theme", self.theme)
        self.apply_theme()
        if self.on_theme_changed_callback:
            self.on_theme_changed_callback(self.theme)

    def _hover_paste(self, is_hover: bool):
        c = "#059669" if is_hover else "#10b981"
        self.paste_btn.config(bg=c)
        self.paste_text_lbl.config(bg=c)

    def _hover_button(self, frame: tk.Frame, is_hover: bool):
        is_dark = (self.theme == "dark")
        bg_normal = "#0d1520" if is_dark else "#f8fafc"
        bg_hover = "#162334" if is_dark else "#e2e8f0"
        frame.config(bg=bg_hover if is_hover else bg_normal)
        for child in frame.winfo_children():
            child.config(bg=bg_hover if is_hover else bg_normal)

    def increase_font(self):
        if self.font_size < 30:
            self.font_size += 1
            config.set("clavier_font_size", self.font_size)
            self.lbl_font_size.config(text=str(self.font_size))
            self.franco_text.config(font=("Consolas", max(11, self.font_size - 1)))
            self.arabic_text.config(font=("Segoe UI", max(16, self.font_size + 4)))

    def decrease_font(self):
        if self.font_size > 11:
            self.font_size -= 1
            config.set("clavier_font_size", self.font_size)
            self.lbl_font_size.config(text=str(self.font_size))
            self.franco_text.config(font=("Consolas", max(11, self.font_size - 1)))
            self.arabic_text.config(font=("Segoe UI", max(16, self.font_size + 4)))

    def clear_text(self):
        self.franco_text.delete("1.0", tk.END)
        self.arabic_text.delete("1.0", tk.END)
        self._update_stats()

    def copy_to_clipboard(self):
        text = self.arabic_text.get("1.0", tk.END).strip()
        if not text:
            text = self.franco_text.get("1.0", tk.END).strip()
        if not text:
            return

        self.window.clipboard_clear()
        self.window.clipboard_append(text)

        # Visual feedback animation
        self.copy_text_lbl.config(text="✓  Copied!  تم النسخ", fg="#34d399")
        self.copy_btn.config(bg="#064e3b")
        self.copy_text_lbl.config(bg="#064e3b")
        self.window.after(1200, lambda: (self.copy_text_lbl.config(text="📋  Copy  نسخ"), self.apply_theme()))

    def paste_to_active_app(self):
        text = self.arabic_text.get("1.0", tk.END).strip()
        if not text:
            text = self.franco_text.get("1.0", tk.END).strip()
        if not text:
            return

        self.window.clipboard_clear()
        self.window.clipboard_append(text)
        self.hide()

        target_hwnd = self.last_external_hwnd
        def _execute_paste():
            time.sleep(0.08)
            if target_hwnd and user32.IsWindow(target_hwnd):
                user32.SetForegroundWindow(target_hwnd)
                time.sleep(0.08)

            # Send Ctrl+V
            VK_CONTROL = 0x11
            VK_V = 0x56
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(VK_V, 0, 0, 0)
            user32.keybd_event(VK_V, 0, 2, 0)
            user32.keybd_event(VK_CONTROL, 0, 2, 0)

        threading.Thread(target=_execute_paste, daemon=True).start()

    def _open_settings(self):
        if self.on_open_settings_callback:
            self.on_open_settings_callback()

    def show_cheatsheet(self):
        msg = (
            "Yamli Arabizi (Franco-Arabic) Conversion Guide:\n\n"
            "• 2 = ء / أ   (2ahlan ➔ أهلاً)\n"
            "• 3 = ع       (3arab ➔ عرب)\n"
            "• 3' / gh = غ (3'ourfa ➔ غرفة)\n"
            "• 5 / kh = خ  (5alas ➔ خلص)\n"
            "• 6 = ط       (6awla ➔ طاولة)\n"
            "• 6' / z' = ظ (6'elm ➔ ظلم)\n"
            "• 7 = ح       (7abibi ➔ حبيبي)\n"
            "• 8 / q = ق   (8alb ➔ قلب)\n"
            "• 9 = ص       (9aba7 ➔ صباح)\n"
            "• 9' = ض      (9'arab ➔ ضرب)\n"
            "• ch / sh = ش (chokran ➔ شكراً)\n"
            "• th = ث      (thawra ➔ ثورة)"
        )
        messagebox.showinfo("Arabizi Cheatsheet - دليل أرقام الفرانكو", msg)
