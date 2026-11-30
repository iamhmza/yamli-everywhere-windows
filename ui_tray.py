"""
System Tray Manager for Yamli Everywhere.
Provides dynamic tray icon indicating status, and right-click context menu.
"""

import threading
from PIL import Image, ImageDraw, ImageFont
import pystray
from typing import Callable, Optional
from config import config, APP_VERSION

class TrayManager:
    def __init__(
        self,
        on_toggle_active: Callable[[bool], None],
        on_open_clavier: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_toggle_theme: Callable[[], None],
        on_quit: Callable[[], None]
    ):
        self.on_toggle_active = on_toggle_active
        self.on_open_clavier = on_open_clavier
        self.on_open_settings = on_open_settings
        self.on_toggle_theme = on_toggle_theme
        self.on_quit = on_quit

        self.is_active = bool(config.get("enabled_by_default", True))
        self.icon: Optional[pystray.Icon] = None
        self._thread: Optional[threading.Thread] = None

    def _create_image(self, is_active: bool) -> Image.Image:
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Background circle
        bg_col = (16, 185, 129, 255) if is_active else (100, 116, 139, 255)
        draw.ellipse((2, 2, size - 3, size - 3), fill=bg_col)

        # Draw character
        try:
            font = ImageFont.truetype("segoeui.ttf", 36)
        except Exception:
            font = ImageFont.load_default()

        text = "ع" if is_active else "EN"
        bbox = draw.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        x = (size - w) / 2 - bbox[0]
        y = (size - h) / 2 - bbox[1]
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
        return img

    def start(self):
        toggle_hotkey_name = config.get("toggle_hotkey", "Ctrl+Space")
        clavier_hotkey_name = config.get("clavier_hotkey", "Alt+Y")

        menu = pystray.Menu(
            pystray.MenuItem(
                f"🟢 Yamli Active ({toggle_hotkey_name})",
                self._handle_toggle,
                checked=lambda item: self.is_active
            ),
            pystray.MenuItem(f"⌨️ Open Clavier Arabe ({clavier_hotkey_name})", lambda: self.on_open_clavier()),
            pystray.MenuItem("⚙️ Shortcuts & Settings...", lambda: self.on_open_settings()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("🌙 / ☀️ Toggle Theme", lambda: self.on_toggle_theme()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("❌ Exit", lambda: self.on_quit())
        )

        self.icon = pystray.Icon(
            "YamliEverywhere",
            self._create_image(self.is_active),
            f"Yamli Everywhere v{APP_VERSION} - Smart Arabic Keyboard",
            menu
        )

        def _run():
            self.icon.run()

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def _handle_toggle(self, icon, item):
        self.set_active(not self.is_active)
        self.on_toggle_active(self.is_active)

    def set_active(self, is_active: bool):
        self.is_active = is_active
        if self.icon:
            self.icon.icon = self._create_image(is_active)
            self.icon.title = f"Yamli: {'ON (Arabic)' if is_active else 'OFF (English)'}"

    def update_menu(self):
        """Refreshes the tray menu with updated shortcut labels."""
        if self.icon:
            toggle_hotkey_name = config.get("toggle_hotkey", "Ctrl+Space")
            clavier_hotkey_name = config.get("clavier_hotkey", "Alt+Y")

            self.icon.menu = pystray.Menu(
                pystray.MenuItem(
                    f"🟢 Yamli Active ({toggle_hotkey_name})",
                    self._handle_toggle,
                    checked=lambda item: self.is_active
                ),
                pystray.MenuItem(f"⌨️ Open Clavier Arabe ({clavier_hotkey_name})", lambda: self.on_open_clavier()),
                pystray.MenuItem("⚙️ Shortcuts & Settings...", lambda: self.on_open_settings()),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("🌙 / ☀️ Toggle Theme", lambda: self.on_toggle_theme()),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("❌ Exit", lambda: self.on_quit())
            )

    def stop(self):
        if self.icon:
            self.icon.stop()
