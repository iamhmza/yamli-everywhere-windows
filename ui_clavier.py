"""
Full "Clavier Arabe" Accessible Pop-up Window.
Features a modern Fluent/Glass design, custom minimalist scrollbars, interactive buttons
with hover animations, virtual Arabic keyboard with Arabizi guides, and live transliteration.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
import urllib.parse
import ctypes
from ctypes import wintypes
import time
import threading
from typing import Optional, Callable
from engine import YamliEngine
from config import config, APP_VERSION

user32 = ctypes.windll.user32

# Keyboard Layouts
KEYBOARD_ROWS = [
    [
        ("ذ", ""), ("1", ""), ("2", "ء"), ("3", "ع"), ("4", ""),
        ("5", "خ"), ("6", "ط"), ("7", "ح"), ("8", "ق"), ("9", "ص"), ("0", "")
    ],
    [
        ("ض", "9'"), ("ص", "9"), ("ث", "th"), ("ق", "8"), ("ف", "f"),
        ("غ", "3'"), ("ع", "3"), ("ه", "h"), ("خ", "5"), ("ح", "7"),
        ("ج", "j"), ("د", "d")
    ],
    [
        ("ش", "ch"), ("س", "s"), ("ي", "y"), ("ب", "b"), ("ل", "l"),
        ("ا", "a"), ("ت", "t"), ("ن", "n"), ("م", "m"), ("ك", "k"),
        ("ط", "6")
    ],
    [
        ("ئ", ""), ("ء", "2"), ("ؤ", ""), ("ر", "r"), ("لا", ""),
        ("ى", ""), ("ة", "a"), ("و", "w"), ("ز", "z"), ("ظ", "6'")
    ]
]

# Tashkeel (Arabic Diacritics)
TASHKEEL_LIST = [
    ("َ", "فتحة"),
    ("ِ", "كسرة"),
    ("ُ", "ضمة"),
    ("ً", "تنوين فتح"),
    ("ٍ", "تنوين كسر"),
    ("ٌ", "تنوين ضم"),
    ("ّ", "شدة"),
    ("ْ", "سكون"),
    ("ـ", "تطويل")
]

class ModernButton(tk.Button):
    """Button with smooth hover transition and modern flat styling."""
    def __init__(self, master, bg_normal="#1e293b", bg_hover="#334155", fg="#f8fafc", *args, **kwargs):
        super().__init__(
            master,
            relief="flat",
            borderwidth=0,
            bg=bg_normal,
            fg=fg,
            activebackground=bg_hover,
            activeforeground=fg,
            cursor="hand2",
            *args,
            **kwargs
        )
        self.bg_normal = bg_normal
        self.bg_hover = bg_hover
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def set_colors(self, normal, hover, fg=None):
        self.bg_normal = normal
        self.bg_hover = hover
        self.config(bg=normal, activebackground=hover)
        if fg:
            self.config(fg=fg, activeforeground=fg)

    def _on_enter(self, e):
        self.config(bg=self.bg_hover)

    def _on_leave(self, e):
        self.config(bg=self.bg_normal)


class ClavierArabeWindow:
    def __init__(
        self,
        master: tk.Tk,
        engine: YamliEngine,
        on_open_settings_callback: Optional[Callable[[], None]] = None
    ):
        self.master = master
        self.engine = engine
        self.on_open_settings_callback = on_open_settings_callback
        
        self.window = tk.Toplevel(master)
        self.window.title(f"Yamli - Clavier Arabe v{APP_VERSION} (لوحة المفاتيح العربية)")
        self.window.geometry("880x670")
        self.window.minsize(720, 520)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.window.withdraw()

        self.theme = config.get("theme", "dark")
        self.font_size = config.get("clavier_font_size", 22)
        self.last_external_hwnd = 0
        self.current_word = ""
        self.candidates = []

        self._init_ttk_styles()
        self._build_ui()
        self.apply_theme()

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
        self.text_editor.focus_set()

    def hide(self):
        self.window.withdraw()

    def _init_ttk_styles(self):
        self.style = ttk.Style()
        try:
            self.style.theme_use('clam')
        except Exception:
            pass

    def _configure_scrollbar_style(self, is_dark: bool):
        trough = "#0f172a" if is_dark else "#f1f5f9"
        thumb = "#334155" if is_dark else "#cbd5e1"
        thumb_hover = "#475569" if is_dark else "#94a3b8"

        self.style.configure(
            "Clean.Vertical.TScrollbar",
            gripcount=0,
            background=thumb,
            darkcolor=thumb,
            lightcolor=thumb,
            troughcolor=trough,
            bordercolor=trough,
            arrowsize=0  # Clean modern borderless scrollbar with no clunky arrows!
        )
        self.style.map(
            "Clean.Vertical.TScrollbar",
            background=[('active', thumb_hover), ('pressed', thumb_hover)]
        )

    def _build_ui(self):
        self.root_frame = tk.Frame(self.window)
        self.root_frame.pack(fill="both", expand=True, padx=20, pady=16)

        # 1. Header Bar
        self.header_frame = tk.Frame(self.root_frame)
        self.header_frame.pack(fill="x", pady=(0, 10))

        self.title_label = tk.Label(
            self.header_frame,
            text=f"Yamli Windows v{APP_VERSION} - Clavier Arabe",
            font=("Segoe UI", 14, "bold")
        )
        self.title_label.pack(side="left")

        self.status_badge = tk.Label(
            self.header_frame,
            text="● Online Engine",
            font=("Segoe UI", 9, "bold"),
            fg="#10b981"
        )
        self.status_badge.pack(side="left", padx=12)

        # Right header controls: Settings, Theme, Font size
        self.btn_settings = ModernButton(
            self.header_frame,
            text="⚙️ Shortcuts & Settings",
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
            command=self._open_settings
        )
        self.btn_settings.pack(side="right", padx=4)

        self.btn_theme = ModernButton(
            self.header_frame,
            text="🌙 / ☀️",
            font=("Segoe UI", 9),
            padx=8,
            pady=4,
            command=self.toggle_theme
        )
        self.btn_theme.pack(side="right", padx=3)

        self.btn_font_plus = ModernButton(
            self.header_frame,
            text="A+",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=4,
            command=self.increase_font
        )
        self.btn_font_plus.pack(side="right", padx=2)

        self.btn_font_minus = ModernButton(
            self.header_frame,
            text="A-",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=4,
            command=self.decrease_font
        )
        self.btn_font_minus.pack(side="right", padx=2)

        # 2. Action Toolbar
        self.action_frame = tk.Frame(self.root_frame)
        self.action_frame.pack(fill="x", pady=(0, 8))

        self.btn_paste = ModernButton(
            self.action_frame,
            text="⚡ Paste into App (لصق في التطبيق)",
            font=("Segoe UI", 10, "bold"),
            bg_normal="#059669",
            bg_hover="#10b981",
            fg="#ffffff",
            padx=14,
            pady=6,
            command=self.paste_to_active_app
        )
        self.btn_paste.pack(side="left", padx=(0, 8))

        self.btn_copy = ModernButton(
            self.action_frame,
            text="📋 Copy (نسخ)",
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            command=self.copy_to_clipboard
        )
        self.btn_copy.pack(side="left", padx=4)

        self.btn_clear = ModernButton(
            self.action_frame,
            text="🧹 Clear (مسح)",
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            command=self.clear_text
        )
        self.btn_clear.pack(side="left", padx=4)

        self.btn_cheatsheet = ModernButton(
            self.action_frame,
            text="ℹ️ Arabizi Guide",
            font=("Segoe UI", 9),
            padx=10,
            pady=6,
            command=self.show_cheatsheet
        )
        self.btn_cheatsheet.pack(side="right")

        # 3. Suggestion Candidate Strip
        self.candidate_frame = tk.Frame(self.root_frame, height=38)
        self.candidate_frame.pack(fill="x", pady=(2, 6))
        self.candidate_frame.pack_propagate(False)

        self.candidate_label_info = tk.Label(
            self.candidate_frame,
            text="Type Franco & press Space (اكتب بالفرانكو واضغط مسافة):",
            font=("Segoe UI", 9),
            fg="#94a3b8"
        )
        self.candidate_label_info.pack(side="left", padx=4)

        self.pills_box = tk.Frame(self.candidate_frame)
        self.pills_box.pack(side="left", fill="both", expand=True)

        # 4. Text Editor with Modern Minimalist Scrollbar
        self.editor_card = tk.Frame(self.root_frame, highlightthickness=1.5)
        self.editor_card.pack(fill="both", expand=True, pady=4)

        self.scrollbar = ttk.Scrollbar(self.editor_card, orient="vertical", style="Clean.Vertical.TScrollbar")
        self.scrollbar.pack(side="left", fill="y")

        self.text_editor = tk.Text(
            self.editor_card,
            wrap="word",
            font=("Traditional Arabic", self.font_size),
            padx=16,
            pady=12,
            yscrollcommand=self.scrollbar.set,
            relief="flat",
            borderwidth=0
        )
        self.text_editor.pack(side="right", fill="both", expand=True)
        self.scrollbar.config(command=self.text_editor.yview)

        self.text_editor.tag_configure("arabic", justify="right")
        self.text_editor.bind("<KeyRelease>", self._on_editor_key_release)
        self.text_editor.bind("<space>", self._on_editor_space)
        self.text_editor.bind("<Control-Return>", lambda e: self.paste_to_active_app())

        # 5. Tashkeel (Diacritics) Bar
        self.tashkeel_frame = tk.Frame(self.root_frame)
        self.tashkeel_frame.pack(fill="x", pady=5)

        self.lbl_tashkeel = tk.Label(self.tashkeel_frame, text="التشكيل:", font=("Segoe UI", 9, "bold"))
        self.lbl_tashkeel.pack(side="right", padx=6)
        
        self.tashkeel_buttons = []
        for char, name in TASHKEEL_LIST:
            btn = ModernButton(
                self.tashkeel_frame,
                text=char,
                font=("Traditional Arabic", 16),
                width=3,
                pady=2,
                command=lambda c=char: self.insert_character(c)
            )
            btn.pack(side="right", padx=2)
            self.tashkeel_buttons.append(btn)

        # 6. Virtual Keyboard Tiles
        self.keyboard_frame = tk.Frame(self.root_frame)
        self.keyboard_frame.pack(fill="x", pady=(4, 6))

        self.key_buttons = []
        for row in KEYBOARD_ROWS:
            row_frame = tk.Frame(self.keyboard_frame)
            row_frame.pack(pady=2)

            for char, guide in row:
                btn_text = f"{char}\n{guide}" if guide else char
                btn = ModernButton(
                    row_frame,
                    text=btn_text,
                    font=("Segoe UI", 10, "bold"),
                    width=5,
                    height=2,
                    command=lambda c=char: self.insert_character(c)
                )
                btn.pack(side="left", padx=2)
                self.key_buttons.append((btn, bool(guide)))

        # 7. Bottom Search Engines
        self.bottom_frame = tk.Frame(self.root_frame)
        self.bottom_frame.pack(fill="x", pady=(4, 0))

        self.lbl_search = tk.Label(self.bottom_frame, text="Web Search (بحث سريع):", font=("Segoe UI", 9))
        self.lbl_search.pack(side="left")

        for title, service in [("🔍 Google", "google"), ("🎥 YouTube", "youtube"), ("📖 Wikipedia", "wikipedia")]:
            btn = ModernButton(
                self.bottom_frame,
                text=title,
                font=("Segoe UI", 9),
                padx=8,
                pady=3,
                command=lambda s=service: self.search_web(s)
            )
            btn.pack(side="left", padx=4)

    def apply_theme(self):
        is_dark = (self.theme == "dark")
        self._configure_scrollbar_style(is_dark)

        bg = "#0b0f19" if is_dark else "#f8fafc"
        fg = "#f8fafc" if is_dark else "#0b0f19"
        card_bg = "#151e2e" if is_dark else "#ffffff"
        editor_bg = "#151e2e" if is_dark else "#ffffff"
        border_col = "#1e293b" if is_dark else "#cbd5e1"
        btn_normal = "#1e293b" if is_dark else "#e2e8f0"
        btn_hover = "#334155" if is_dark else "#cbd5e1"

        self.window.config(bg=bg)
        self.root_frame.config(bg=bg)
        self.header_frame.config(bg=bg)
        self.title_label.config(bg=bg, fg=fg)
        self.action_frame.config(bg=bg)
        self.candidate_frame.config(bg=bg)
        self.candidate_label_info.config(bg=bg)
        self.pills_box.config(bg=bg)
        self.editor_card.config(bg=editor_bg, highlightbackground=border_col)
        self.tashkeel_frame.config(bg=bg)
        self.lbl_tashkeel.config(bg=bg, fg=fg)
        self.keyboard_frame.config(bg=bg)
        self.bottom_frame.config(bg=bg)
        self.lbl_search.config(bg=bg, fg=fg)

        self.text_editor.config(bg=editor_bg, fg=fg, insertbackground=fg)

        # Style header & action buttons
        for btn in [self.btn_settings, self.btn_theme, self.btn_font_plus, self.btn_font_minus, self.btn_copy, self.btn_clear, self.btn_cheatsheet]:
            btn.set_colors(btn_normal, btn_hover, fg)

        # Style keyboard keycaps
        for btn, has_guide in self.key_buttons:
            k_normal = "#151e2e" if is_dark else "#ffffff"
            k_hover = "#0369a1" if is_dark else "#e0f2fe"
            btn.set_colors(k_normal, k_hover, fg)

        # Style tashkeel buttons
        for btn in self.tashkeel_buttons:
            btn.set_colors(card_bg, "#047857", fg)

        # Style bottom buttons
        for child in self.bottom_frame.winfo_children():
            if isinstance(child, ModernButton):
                child.set_colors(btn_normal, btn_hover, fg)

    def toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        config.set("theme", self.theme)
        self.apply_theme()

    def _open_settings(self):
        if self.on_open_settings_callback:
            self.on_open_settings_callback()

    def increase_font(self):
        if self.font_size < 40:
            self.font_size += 2
            config.set("clavier_font_size", self.font_size)
            self.text_editor.config(font=("Traditional Arabic", self.font_size))

    def decrease_font(self):
        if self.font_size > 14:
            self.font_size -= 2
            config.set("clavier_font_size", self.font_size)
            self.text_editor.config(font=("Traditional Arabic", self.font_size))

    def insert_character(self, char: str):
        self.text_editor.insert(tk.INSERT, char)
        self.text_editor.tag_add("arabic", "1.0", "end")
        self.text_editor.focus_set()

    def clear_text(self):
        self.text_editor.delete("1.0", tk.END)
        self._clear_pills()

    def copy_to_clipboard(self):
        text = self.text_editor.get("1.0", tk.END).strip()
        if not text:
            return
        self.window.clipboard_clear()
        self.window.clipboard_append(text)
        
        # Animated visual feedback
        prev_text = self.btn_copy.cget("text")
        self.btn_copy.config(text="✓ Copied!", bg="#10b981", fg="#ffffff")
        self.master.after(1200, lambda: (self.btn_copy.config(text=prev_text), self.apply_theme()))

    def paste_to_active_app(self):
        text = self.text_editor.get("1.0", tk.END).strip()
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

    def search_web(self, service: str):
        text = self.text_editor.get("1.0", tk.END).strip()
        if not text:
            return
        encoded = urllib.parse.quote(text)
        if service == "google":
            url = f"https://www.google.com/search?q={encoded}"
        elif service == "youtube":
            url = f"https://www.youtube.com/results?search_query={encoded}"
        else:
            url = f"https://ar.wikipedia.org/wiki/Special:Search?search={encoded}"
        webbrowser.open(url)

    def show_cheatsheet(self):
        msg = (
            "Yamli Arabizi (Franco-Arabic) Conversion Guide:\n\n"
            "• 2 = ء / أ (2ahlan -> أهلاً)\n"
            "• 3 = ع (3arab -> عرب)\n"
            "• 3' = غ (3'ourfa -> غرفة)\n"
            "• 5 = خ (5alas -> خلص)\n"
            "• 6 = ط (6awla -> طاولة)\n"
            "• 6' = ظ (6'elm -> ظلم)\n"
            "• 7 = ح (7abibi -> حبيبي)\n"
            "• 8 = ق (8alb -> قلب)\n"
            "• 9 = ص (9aba7 -> صباح)\n"
            "• 9' = ض (9'arab -> ضرب)\n"
            "• ch / sh = ش (chokran -> شكراً)\n"
            "• kh = خ (kheir -> خير)\n"
            "• gh = غ (ghali -> غالي)\n"
            "• th = ث (thawra -> ثورة)"
        )
        messagebox.showinfo("Arabizi Cheatsheet - دليل أرقام الفرانكو", msg)

    def _get_current_word(self) -> (str, str, str):
        cursor_pos = self.text_editor.index(tk.INSERT)
        line, col = map(int, cursor_pos.split('.'))
        line_text = self.text_editor.get(f"{line}.0", cursor_pos)

        import re
        match = re.search(r'([a-zA-Z][a-zA-Z0-9\'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9\'’]*)$', line_text)
        if match:
            word = match.group(0)
            start_col = col - len(word)
            return word, f"{line}.{start_col}", cursor_pos
        return "", "", ""

    def _on_editor_key_release(self, event):
        if event.keysym in ("space", "Return", "Escape", "Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R"):
            return

        word, start, end = self._get_current_word()
        if word:
            self.current_word = word
            cands = self.engine.instant_transliterate(word)
            self._render_pills(cands)

            def _on_cloud(w, cloud_cands):
                if self.current_word == w and cloud_cands:
                    self.master.after(0, lambda: self._render_pills(cloud_cands))

            self.engine.transliterate_async(word, _on_cloud)
        else:
            self._clear_pills()

    def _on_editor_space(self, event):
        word, start, end = self._get_current_word()
        if word and self.candidates:
            top_cand = self.candidates[0]
            self.text_editor.delete(start, end)
            self.text_editor.insert(start, top_cand + " ")
            self.text_editor.tag_add("arabic", "1.0", "end")
            self._clear_pills()
            return "break"
        return None

    def _render_pills(self, candidates):
        self.candidates = candidates
        self._clear_pills()
        
        is_dark = (self.theme == "dark")
        for idx, cand in enumerate(candidates[:6], 1):
            is_first = (idx == 1)
            p_normal = "#064e3b" if is_first else ("#1e293b" if is_dark else "#f1f5f9")
            p_hover = "#059669" if is_first else ("#334155" if is_dark else "#e2e8f0")
            p_fg = "#6ee7b7" if is_first else ("#f8fafc" if is_dark else "#0b0f19")

            btn = ModernButton(
                self.pills_box,
                text=f"{idx}. {cand}",
                font=("Segoe UI", 10, "bold"),
                bg_normal=p_normal,
                bg_hover=p_hover,
                fg=p_fg,
                padx=8,
                pady=2,
                command=lambda c=cand: self._select_candidate(c)
            )
            btn.pack(side="left", padx=3)

    def _select_candidate(self, cand: str):
        word, start, end = self._get_current_word()
        if start and end:
            self.text_editor.delete(start, end)
            self.text_editor.insert(start, cand + " ")
            self.text_editor.tag_add("arabic", "1.0", "end")
            self.text_editor.focus_set()
            self._clear_pills()

    def _clear_pills(self):
        for child in self.pills_box.winfo_children():
            child.destroy()
