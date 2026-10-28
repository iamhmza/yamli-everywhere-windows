"""
Modern Settings & Shortcuts Configuration Dialog.
Allows users to customize global hotkeys, sound feedback, candidate overlay, and themes.
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional
from config import config, AVAILABLE_TOGGLE_HOTKEYS, AVAILABLE_CLAVIER_HOTKEYS, APP_VERSION

class SettingsDialog:
    def __init__(self, master: tk.Tk, on_settings_saved: Optional[Callable[[], None]] = None):
        self.master = master
        self.on_settings_saved = on_settings_saved

        self.window = tk.Toplevel(master)
        self.window.title(f"Yamli - Settings & Shortcuts v{APP_VERSION}")
        self.window.geometry("520x480")
        self.window.resizable(False, False)
        self.window.attributes("-topmost", True)
        self.window.withdraw()

        self.theme = config.get("theme", "dark")
        self._build_ui()
        self.apply_theme()

    def show(self):
        # Refresh values from config
        self.toggle_var.set(config.get("toggle_hotkey", "Ctrl+Space"))
        self.clavier_var.set(config.get("clavier_hotkey", "Alt+Y"))
        self.overlay_var.set(config.get("show_overlay", True))
        self.sound_var.set(config.get("sound_feedback", True))
        self.theme = config.get("theme", "dark")
        self.apply_theme()

        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def hide(self):
        self.window.withdraw()

    def _build_ui(self):
        self.container = tk.Frame(self.window, padx=24, pady=20)
        self.container.pack(fill="both", expand=True)

        # Header Title
        self.title_lbl = tk.Label(
            self.container,
            text="⚙️ Preferences & Shortcuts",
            font=("Segoe UI", 14, "bold")
        )
        self.title_lbl.pack(anchor="w", pady=(0, 4))

        self.subtitle_lbl = tk.Label(
            self.container,
            text="Customize your system-wide typing shortcuts and behavior.",
            font=("Segoe UI", 9),
            fg="#94a3b8"
        )
        self.subtitle_lbl.pack(anchor="w", pady=(0, 16))

        # --- Section 1: Keyboard Shortcuts ---
        self.sec1_card = tk.LabelFrame(
            self.container,
            text=" Keyboard Shortcuts ",
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=12
        )
        self.sec1_card.pack(fill="x", pady=(0, 14))

        # Toggle Hotkey row
        r1 = tk.Frame(self.sec1_card)
        r1.pack(fill="x", pady=5)
        self.lbl_toggle = tk.Label(r1, text="Toggle Yamli Mode (ON / OFF):", font=("Segoe UI", 9))
        self.lbl_toggle.pack(side="left")

        self.toggle_var = tk.StringVar(value=config.get("toggle_hotkey", "Ctrl+Space"))
        self.combo_toggle = ttk.Combobox(
            r1,
            textvariable=self.toggle_var,
            values=AVAILABLE_TOGGLE_HOTKEYS,
            state="readonly",
            width=16,
            font=("Segoe UI", 9)
        )
        self.combo_toggle.pack(side="right")

        # Clavier Hotkey row
        r2 = tk.Frame(self.sec1_card)
        r2.pack(fill="x", pady=5)
        self.lbl_clavier = tk.Label(r2, text="Open Clavier Arabe Window:", font=("Segoe UI", 9))
        self.lbl_clavier.pack(side="left")

        self.clavier_var = tk.StringVar(value=config.get("clavier_hotkey", "Alt+Y"))
        self.combo_clavier = ttk.Combobox(
            r2,
            textvariable=self.clavier_var,
            values=AVAILABLE_CLAVIER_HOTKEYS,
            state="readonly",
            width=16,
            font=("Segoe UI", 9)
        )
        self.combo_clavier.pack(side="right")

        # --- Section 2: Typing & Candidate Overlay ---
        self.sec2_card = tk.LabelFrame(
            self.container,
            text=" Typing & Overlay Behavior ",
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=10
        )
        self.sec2_card.pack(fill="x", pady=(0, 16))

        self.overlay_var = tk.BooleanVar(value=config.get("show_overlay", True))
        self.chk_overlay = tk.Checkbutton(
            self.sec2_card,
            text="Show floating candidate suggestions tooltip near caret",
            variable=self.overlay_var,
            font=("Segoe UI", 9)
        )
        self.chk_overlay.pack(anchor="w", pady=3)

        self.sound_var = tk.BooleanVar(value=config.get("sound_feedback", True))
        self.chk_sound = tk.Checkbutton(
            self.sec2_card,
            text="Play subtle audio chime when toggling modes",
            variable=self.sound_var,
            font=("Segoe UI", 9)
        )
        self.chk_sound.pack(anchor="w", pady=3)

        self.info_lbl = tk.Label(
            self.sec2_card,
            text="Tip: Arabizi numbers (2,3,5,6,7,8,9) are typed as letters. To select candidate #2..9, use Alt+2..Alt+9 or click the pill.",
            font=("Segoe UI", 8),
            fg="#94a3b8",
            wraplength=440,
            justify="left"
        )
        self.info_lbl.pack(anchor="w", pady=(4, 2))

        # Bottom Buttons
        self.btn_frame = tk.Frame(self.container)
        self.btn_frame.pack(fill="x", side="bottom")

        self.btn_cancel = tk.Button(
            self.btn_frame,
            text="Cancel",
            font=("Segoe UI", 9),
            relief="flat",
            padx=16,
            pady=6,
            command=self.hide
        )
        self.btn_cancel.pack(side="right", padx=(8, 0))

        self.btn_save = tk.Button(
            self.btn_frame,
            text="✓ Save & Apply (حفظ)",
            font=("Segoe UI", 10, "bold"),
            bg="#10b981",
            fg="#ffffff",
            relief="flat",
            padx=18,
            pady=6,
            command=self._save
        )
        self.btn_save.pack(side="right")

    def apply_theme(self):
        is_dark = (self.theme == "dark")
        bg = "#0b0f19" if is_dark else "#f8fafc"
        fg = "#f8fafc" if is_dark else "#0b0f19"
        card_bg = "#151e2e" if is_dark else "#ffffff"
        border_col = "#1e293b" if is_dark else "#e2e8f0"
        btn_bg = "#1e293b" if is_dark else "#e2e8f0"

        self.window.config(bg=bg)
        self.container.config(bg=bg)
        self.title_lbl.config(bg=bg, fg=fg)
        self.subtitle_lbl.config(bg=bg)
        self.btn_frame.config(bg=bg)

        for card in [self.sec1_card, self.sec2_card]:
            card.config(bg=card_bg, fg="#38bdf8" if is_dark else "#0284c7")
            for child in card.winfo_children():
                if isinstance(child, tk.Frame):
                    child.config(bg=card_bg)
                    for f_child in child.winfo_children():
                        if isinstance(f_child, tk.Label):
                            f_child.config(bg=card_bg, fg=fg)
                elif isinstance(child, tk.Checkbutton):
                    child.config(bg=card_bg, fg=fg, selectcolor=card_bg, activebackground=card_bg, activeforeground=fg)
                elif isinstance(child, tk.Label):
                    child.config(bg=card_bg)

        self.btn_cancel.config(bg=btn_bg, fg=fg)

    def _save(self):
        config.set("toggle_hotkey", self.toggle_var.get())
        config.set("clavier_hotkey", self.clavier_var.get())
        config.set("show_overlay", self.overlay_var.get())
        config.set("sound_feedback", self.sound_var.get())

        if self.on_settings_saved:
            self.on_settings_saved()

        self.hide()
