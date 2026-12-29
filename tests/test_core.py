"""
Unit tests for Yamli Everywhere core modules (engine, config, hook, tray, UIA, Win32).
"""

import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config as config_mod  # noqa: E402
from engine import FAILURE_THRESHOLD, YamliEngine  # noqa: E402
from hook_manager import HookManager, VK_F7, VK_F8, VK_SPACE  # noqa: E402
import logging_utils  # noqa: E402
from ui_clavier import ClavierArabeWindow, refine_arabic_punctuation, set_clipboard_text  # noqa: E402
from ui_tray import TrayManager  # noqa: E402
from uia_utils import get_uia_caret_position, is_uia_password_focused  # noqa: E402
from win32_utils import is_webview2_installed  # noqa: E402


class TestYamliEngine(unittest.TestCase):
    def setUp(self):
        self.engine = YamliEngine(max_cache_size=3)

    def tearDown(self):
        self.engine.shutdown()

    def test_instant_transliterate_common_and_rules(self):
        self.assertEqual(self.engine.instant_transliterate("salam")[0], "سلام")
        self.assertEqual(self.engine.instant_transliterate("3afak")[0], "عافاك")
        self.assertEqual(self.engine.instant_transliterate(""), [])

    def test_offline_provider_makes_zero_network_calls(self):
        with patch.object(self.engine, "_query_yamli") as m_yamli, patch.object(
            self.engine, "_query_google"
        ) as m_google:
            res = self.engine.transliterate("mar7aba", preferred_provider="offline")
            self.assertEqual(res[0], "مرحبا")
            m_yamli.assert_not_called()
            m_google.assert_not_called()

    def test_stale_client_recursion_bounded_to_one_retry(self):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"staleClient": True, "serverBuild": "9999", "r": ""}
        fake_session = MagicMock()
        fake_session.get.return_value = fake_resp

        with patch.object(self.engine, "_get_session", return_value=fake_session):
            res = self.engine._query_yamli("salam")
            self.assertEqual(res, [])
            self.assertEqual(fake_session.get.call_count, 2)
            self.assertEqual(self.engine.server_build, "9999")

    def test_circuit_breaker_opens_after_failures(self):
        with patch.object(self.engine, "_query_yamli", return_value=[]) as m_yamli, patch.object(
            self.engine, "_query_google", return_value=[]
        ):
            for i in range(FAILURE_THRESHOLD):
                self.engine.transliterate(f"word{i}", preferred_provider="yamli")
            self.assertFalse(self.engine.is_online())

            calls_before = m_yamli.call_count
            self.engine.transliterate("word_after", preferred_provider="yamli")
            self.assertEqual(m_yamli.call_count, calls_before)

    def test_lru_cache_eviction(self):
        for word in ["w1", "w2", "w3", "w4"]:
            self.engine.transliterate(word, preferred_provider="offline")
        self.assertEqual(len(self.engine.cache), 3)
        self.assertNotIn(("offline", "w1"), self.engine.cache)
        self.assertIn(("offline", "w4"), self.engine.cache)

    def test_text_block_preserves_urls_and_numbers(self):
        text = "salam 123 https://example.com/a?b=1 mar7aba!"
        with patch.object(self.engine, "_query_yamli") as m_yamli:
            out = self.engine.transliterate_text_block(text, preferred_provider="offline")
            m_yamli.assert_not_called()
        self.assertIn("سلام", out)
        self.assertIn("123", out)
        self.assertIn("https://example.com/a?b=1", out)
        self.assertIn("مرحبا", out)

    def test_mixed_script_and_addresses_are_not_sent_for_conversion(self):
        text = "سلام 🌍 a.b+tag@example.org HTTPS://example.org/x?a=1,b=2 www.site.test 123"
        with patch.object(self.engine, "transliterate") as convert:
            result = self.engine.transliterate_text_block(text, preferred_provider="yamli")
            self.assertEqual(refine_arabic_punctuation(result), text)
            convert.assert_not_called()

    def test_shutdown_closes_tracked_sessions(self):
        mock_sess = MagicMock()
        self.engine._sessions.append(mock_sess)
        self.engine.shutdown()
        mock_sess.close.assert_called_once()
        self.assertEqual(self.engine._sessions, [])


class TestConfigThreadSafety(unittest.TestCase):
    def test_provider_requires_explicit_online_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            with patch.object(config_mod, "CONFIG_FILE", path):
                self.assertEqual(config_mod.Config().get("preferred_provider"), "offline")
                for saved, expected in [("invalid", "offline"), ("google", "google"), ("yamli", "yamli")]:
                    path.write_text(json.dumps({"preferred_provider": saved}), encoding="utf8")
                    self.assertEqual(config_mod.Config().get("preferred_provider"), expected)

    def test_defaults_atomic_save_and_concurrency(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig_file = config_mod.CONFIG_FILE
            config_mod.CONFIG_FILE = Path(tmp) / "config.json"
            try:
                cfg = config_mod.Config()
                self.assertIn("1password.exe", cfg.get("excluded_processes"))
                errors = []

                def writer(idx):
                    try:
                        for j in range(10):
                            cfg.set(f"k_{idx}", j)
                            _ = cfg.get(f"k_{idx}")
                    except Exception as exc:
                        errors.append(exc)

                threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(errors, [])

                # Verify valid JSON and zero leftover temp files
                parsed = json.loads(config_mod.CONFIG_FILE.read_text(encoding="utf-8"))
                self.assertEqual(parsed["k_0"], 9)
                leftovers = [p for p in Path(tmp).iterdir() if p.name.startswith(".config_")]
                self.assertEqual(leftovers, [])
            finally:
                config_mod.CONFIG_FILE = orig_file


class TestHookAndTray(unittest.TestCase):
    def setUp(self):
        self.hook = HookManager(
            engine=MagicMock(),
            overlay=MagicMock(),
            toast=MagicMock(),
        )

    def test_toggle_hotkeys(self):
        with patch.object(config_mod.config, "get", return_value="Ctrl+Space"):
            self.assertTrue(self.hook._matches_toggle_hotkey(VK_SPACE, True, False, False))
            self.assertFalse(self.hook._matches_toggle_hotkey(VK_SPACE, True, True, False))
        with patch.object(config_mod.config, "get", return_value="F8"):
            self.assertTrue(self.hook._matches_toggle_hotkey(VK_F8, False, False, False))

    def test_clavier_hotkeys_including_win_y(self):
        with patch.object(config_mod.config, "get", return_value="Win+Y"):
            self.assertTrue(self.hook._matches_clavier_hotkey(0x59, False, False, False, win=True))
            self.assertFalse(self.hook._matches_clavier_hotkey(0x59, False, True, False, win=False))
        with patch.object(config_mod.config, "get", return_value="F7"):
            self.assertTrue(self.hook._matches_clavier_hotkey(VK_F7, False, False, False, win=False))

    def test_tray_initializes_from_enabled_by_default(self):
        noop = lambda *a: None
        with patch.object(config_mod.config, "get", return_value=False):
            tray = TrayManager(noop, noop, noop, noop, noop)
            self.assertFalse(tray.is_active)

    def test_update_candidates_skips_cloud_when_uia_password_active(self):
        self.hook.engine.instant_transliterate.return_value = ["ب"]
        self.hook.buffer = "p"
        self.hook._uia_password_active = False
        self.hook._update_candidates("p")
        self.hook._uia_password_active = True
        time.sleep(0.15)
        self.hook.engine.transliterate_async.assert_not_called()
        self.hook.stop()


class TestClavierAndPlatformHelpers(unittest.TestCase):
    def test_paste_skips_missing_target_and_preserves_clipboard(self):
        window = MagicMock(last_external_hwnd=0)
        window._is_valid_external_window.return_value = False
        with patch("ui_clavier.set_clipboard_text") as copy:
            self.assertFalse(ClavierArabeWindow._paste_into_app(window, "مرحبا"))
            copy.assert_not_called()

    @patch("ui_clavier.time.sleep")
    @patch("ui_clavier.threading.Thread")
    @patch("ui_clavier._send_ctrl_v")
    @patch("ui_clavier._force_foreground", return_value=True)
    @patch("ui_clavier.user32")
    @patch("ui_clavier.set_clipboard_text", return_value=True)
    def test_paste_cancels_when_focus_changes(self, copy, windows, focus, paste, thread, sleep):
        window = MagicMock(last_external_hwnd=100, _hwnd=200)
        windows.GetForegroundWindow.side_effect = [100, 300]
        self.assertTrue(ClavierArabeWindow._paste_into_app(window, "مرحبا"))
        thread.call_args.kwargs["target"]()
        paste.assert_not_called()

    def test_refine_arabic_punctuation(self):
        self.assertEqual(refine_arabic_punctuation("سلام, كيف حالك?;"), "سلام، كيف حالك؟؛")

    @unittest.skipUnless(os.getenv("YAMLI_TEST_CLIPBOARD") == "1", "Requires a disposable clipboard")
    def test_clipboard_roundtrip(self):
        import win32clipboard
        import win32con

        sample = "مرحبا بالعالم ١٢٣"
        self.assertTrue(set_clipboard_text(sample))
        win32clipboard.OpenClipboard()
        try:
            got = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        self.assertEqual(got, sample)
        self.assertFalse(set_clipboard_text(""))

    def test_webview2_and_uia_helpers_safe(self):
        self.assertTrue(is_webview2_installed())
        self.assertIsInstance(is_uia_password_focused(), bool)
        caret = get_uia_caret_position()
        self.assertTrue(caret is None or (isinstance(caret, tuple) and len(caret) == 2))

    def test_logging_single_rotating_handler(self):
        _ = logging_utils.get_logger("test1")
        _ = logging_utils.get_logger("test2")
        root = logging.getLogger("yamli")
        rotating = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        self.assertEqual(len(rotating), 1)

    def test_clavier_css_declares_color_schemes(self):
        css = (PROJECT_ROOT / "assets" / "clavier.css").read_text(encoding="utf-8")
        self.assertIn("color-scheme: dark;", css)
        self.assertIn("color-scheme: light;", css)
        self.assertIn("select option", css)


if __name__ == "__main__":
    unittest.main()
