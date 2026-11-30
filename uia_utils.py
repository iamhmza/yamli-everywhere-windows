"""
Windows UI Automation helpers for browser/Electron/Win11 caret positioning
and password-field detection (e.g. <input type="password"> in Chrome/Edge).
Gracefully degrades when .NET WPF UIAutomation assemblies are unavailable.
"""

import os
import threading
from typing import Optional, Tuple

_init_lock = threading.Lock()
_initialized = False
_AutomationElement = None
_TextPattern = None
_System = None


def _ensure_uia() -> bool:
    global _initialized, _AutomationElement, _TextPattern, _System
    if _initialized:
        return _AutomationElement is not None

    with _init_lock:
        if _initialized:
            return _AutomationElement is not None
        _initialized = True
        try:
            import clr
            import System

            wpf_dir = os.path.join(
                os.environ.get("WINDIR", r"C:\Windows"),
                "Microsoft.NET",
                "Framework64",
                "v4.0.30319",
                "WPF",
            )
            client_dll = os.path.join(wpf_dir, "UIAutomationClient.dll")
            types_dll = os.path.join(wpf_dir, "UIAutomationTypes.dll")
            if os.path.isfile(client_dll) and os.path.isfile(types_dll):
                clr.AddReference(client_dll)
                clr.AddReference(types_dll)
            else:
                clr.AddReference("UIAutomationClient")
                clr.AddReference("UIAutomationTypes")

            from System.Windows.Automation import AutomationElement, TextPattern

            _AutomationElement = AutomationElement
            _TextPattern = TextPattern
            _System = System
            return True
        except Exception:
            _AutomationElement = None
            _TextPattern = None
            return False


def is_uia_password_focused() -> bool:
    """Returns True if the currently focused UIA element is marked IsPassword."""
    if not _ensure_uia():
        return False
    try:
        el = _AutomationElement.FocusedElement
        if el is not None:
            return bool(el.Current.IsPassword)
    except Exception:
        pass
    return False


def get_uia_caret_position() -> Optional[Tuple[int, int]]:
    """
    Retrieves screen (x, y) below the active text caret via UI Automation TextPattern.
    Works in Chrome, Edge, Electron apps, and Windows 11 Notepad where GetGUIThreadInfo
    returns no caret handle.
    """
    if not _ensure_uia():
        return None
    try:
        el = _AutomationElement.FocusedElement
        if el is None:
            return None
        ok, pattern = el.TryGetCurrentPattern(_TextPattern.Pattern)
        if not ok or pattern is None:
            return None
        selection = pattern.GetSelection()
        if selection is None or selection.Length == 0:
            return None
        rects = selection[0].GetBoundingRectangles()
        if rects is None or rects.Length == 0:
            return None
        r = rects[0]
        if (
            _System.Double.IsNaN(r.Left)
            or _System.Double.IsInfinity(r.Left)
            or _System.Double.IsNaN(r.Bottom)
            or _System.Double.IsInfinity(r.Bottom)
        ):
            return None
        return int(r.Left), int(r.Bottom) + 8
    except Exception:
        return None
