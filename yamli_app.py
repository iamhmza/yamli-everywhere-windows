"""
Yamli Everywhere - Main Application Coordinator.
Integrates the transliteration engine, global keyboard hook, floating overlay,
unified WebView2 Clavier Arabe window, and system tray icon.
"""

import queue
import threading
import tkinter as tk
from typing import Callable
import winsound

from config import APP_NAME, APP_VERSION, config
from engine import YamliEngine
from hook_manager import HookManager
from logging_utils import get_logger, install_exception_hooks
from ui_clavier import ClavierArabeWindow

_logger = get_logger("app")
from ui_overlay import CandidateOverlay, HudToast
from ui_tray import TrayManager
from win32_utils import (
    ERROR_ALREADY_EXISTS,
    SW_RESTORE,
    enable_dpi_awareness,
    is_webview2_installed,
    kernel32,
    show_error_dialog,
    user32,
)

__version__ = APP_VERSION

_MUTEX_NAME = "Local\\YamliEverywhereSingleInstance"
_IPC_PIPE_NAME = r"\\.\pipe\YamliEverywhereIPC"


def _send_pipe_command(command: bytes) -> bool:
    try:
        import win32file
        handle = win32file.CreateFile(
            _IPC_PIPE_NAME,
            win32file.GENERIC_WRITE,
            0,
            None,
            win32file.OPEN_EXISTING,
            0,
            None,
        )
        try:
            win32file.WriteFile(handle, command)
            return True
        finally:
            win32file.CloseHandle(handle)
    except Exception:
        return False


class YamliApplication:
    def __init__(self):
        self.engine = YamliEngine()
        self.current_theme = config.get("theme", "dark")
        self._quitting = False

        # Thread-safe command queue drained solely on the Tkinter thread
        self._tk_queue: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._tk_ready = threading.Event()
        self.tk_thread = threading.Thread(target=self._run_tk_thread, daemon=True, name="yamli-tk")
        self.tk_thread.start()
        self._tk_ready.wait()

        # Unified WebView2 Clavier Arabe + Settings modal
        self.clavier = ClavierArabeWindow(
            engine=self.engine,
            on_settings_saved_callback=self._on_settings_saved,
            on_theme_changed_callback=self._on_theme_changed,
        )

        self.hook = HookManager(
            engine=self.engine,
            overlay=self.overlay,
            toast=self.toast,
            on_toggle_callback=self._on_hook_toggled,
            on_clavier_open_callback=self._open_clavier_safe,
            clavier_window_getter=self.clavier.get_hwnd,
        )

        self.tray = TrayManager(
            on_toggle_active=self._on_tray_toggle,
            on_open_clavier=self._open_clavier_safe,
            on_open_settings=self._open_settings_safe,
            on_toggle_theme=self._toggle_theme,
            on_quit=self.quit,
        )

        self._ipc_thread = threading.Thread(
            target=self._run_ipc_server, daemon=True, name="yamli-ipc"
        )

    def _post_to_tk(self, fn: Callable[[], None]) -> None:
        self._tk_queue.put(fn)

    def _drain_tk_queue(self) -> None:
        had_work = False
        while True:
            try:
                fn = self._tk_queue.get_nowait()
            except queue.Empty:
                break
            had_work = True
            try:
                fn()
            except Exception as e:
                _logger.warning("Tk dispatch error: %s", e)
        if not self._quitting:
            delay_ms = 25 if had_work else 150
            self.root.after(delay_ms, self._drain_tk_queue)

    def _run_tk_thread(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.overlay = CandidateOverlay(
            self.root, theme=self.current_theme, tk_dispatch=self._post_to_tk
        )
        self.toast = HudToast(self.root, tk_dispatch=self._post_to_tk)
        self.root.after(30, self._drain_tk_queue)
        self._tk_ready.set()
        self.root.mainloop()

    def _run_ipc_server(self) -> None:
        try:
            import win32file
            import win32pipe
        except Exception:
            return

        while not self._quitting:
            pipe = None
            try:
                reject_remote = getattr(win32pipe, "PIPE_REJECT_REMOTE_CLIENTS", 0x00000008)
                pipe = win32pipe.CreateNamedPipe(
                    _IPC_PIPE_NAME,
                    win32pipe.PIPE_ACCESS_INBOUND,
                    (
                        win32pipe.PIPE_TYPE_MESSAGE
                        | win32pipe.PIPE_READMODE_MESSAGE
                        | win32pipe.PIPE_WAIT
                        | reject_remote
                    ),
                    1,
                    256,
                    256,
                    0,
                    None,
                )
                win32pipe.ConnectNamedPipe(pipe, None)
                _, data = win32file.ReadFile(pipe, 64)
                cmd = data.strip().upper()
                if cmd == b"QUIT" or self._quitting:
                    break
                if cmd == b"SHOW":
                    self.clavier.show()
            except Exception:
                if self._quitting:
                    break
            finally:
                if pipe is not None:
                    try:
                        win32pipe.DisconnectNamedPipe(pipe)
                    except Exception:
                        pass
                    try:
                        win32file.CloseHandle(pipe)
                    except Exception:
                        pass

    def start(self):
        self._ipc_thread.start()
        self.hook.start()
        self.tray.start()

        toggle_hotkey_name = config.get("toggle_hotkey", "Ctrl+Space")
        clavier_hotkey_name = config.get("clavier_hotkey", "Alt+Y")

        startup_toast = threading.Timer(
            0.4,
            lambda: self.toast.show(
                f"🟢 Yamli Ready v{APP_VERSION}! ({toggle_hotkey_name}: Toggle  •  {clavier_hotkey_name}: Clavier)",
                is_active=True,
            ),
        )
        startup_toast.daemon = True
        startup_toast.start()

        # Blocking pywebview loop on main thread
        self.clavier.start()

    def _play_toggle_chime(self, is_active: bool):
        def _beep():
            try:
                winsound.MessageBeep(winsound.MB_OK if is_active else winsound.MB_ICONASTERISK)
            except Exception:
                pass

        threading.Thread(target=_beep, daemon=True).start()

    def _on_hook_toggled(self, is_active: bool):
        self.tray.set_active(is_active)
        if config.get("sound_feedback", True):
            self._play_toggle_chime(is_active)

    def _on_tray_toggle(self, is_active: bool):
        self.hook.toggle(explicit_state=is_active)

    def _open_clavier_safe(self):
        self.clavier.show()

    def _open_settings_safe(self):
        self.clavier.open_settings()

    def _on_settings_saved(self):
        self.tray.update_menu()
        self.clavier.apply_theme()
        self.clavier.update_engine_status()
        self.overlay.set_theme(config.get("theme", "dark"))
        toggle_hotkey = config.get("toggle_hotkey", "Ctrl+Space")
        self.toast.show(f"✓ Settings Updated! ({toggle_hotkey})", is_active=True)

    def _toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        config.set("theme", self.current_theme)
        self.overlay.set_theme(self.current_theme)
        self.clavier.apply_theme(self.current_theme)

    def _on_theme_changed(self, theme: str):
        self.current_theme = theme
        self.overlay.set_theme(theme)

    def quit(self):
        self._quitting = True
        self.hook.stop()
        self.tray.stop()
        self.engine.shutdown()
        _send_pipe_command(b"QUIT")
        self._post_to_tk(self.root.quit)
        self.clavier.destroy()


def _focus_existing_instance() -> None:
    if _send_pipe_command(b"SHOW"):
        return
    title = f"Yamli - Clavier Arabe v{APP_VERSION}"
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)


def main():
    install_exception_hooks()
    enable_dpi_awareness()

    if not is_webview2_installed():
        show_error_dialog(
            f"{APP_NAME} - Missing Prerequisite",
            "Microsoft Edge WebView2 Runtime is required to run Yamli Everywhere.\n\n"
            "Please install it from:\nhttps://developer.microsoft.com/en-us/microsoft-edge/webview2/",
        )
        return

    mutex = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if mutex and kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        _focus_existing_instance()
        kernel32.CloseHandle(mutex)
        return

    try:
        app = YamliApplication()
        app.start()
    finally:
        if mutex:
            kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
