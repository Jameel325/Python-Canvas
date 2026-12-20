"""Small touches that only apply on some operating systems.

Everything here is best-effort: if a call isn't available (for example on an
older Windows version), it is skipped silently and the app still works.
"""

from __future__ import annotations

import sys

APP_USER_MODEL_ID = "PythonCanvas.PythonCanvas"


def set_app_user_model_id() -> None:
    """Give the app its own identity on the Windows taskbar.

    Without this, Windows groups the window under ``python.exe`` and shows the
    Python icon instead of the Python Canvas icon when running from source.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass


def style_title_bar(window_id: int, caption: str = "#0E0D15", text: str = "#C9C5E0") -> None:
    """Make the Windows title bar dark and, on Windows 11, match the canvas colour.

    *window_id* is the native window handle (``int(widget.winId())``).
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        dwm = ctypes.windll.dwmapi

        def set_attribute(attribute: int, value: int) -> None:
            data = wintypes.DWORD(value)
            dwm.DwmSetWindowAttribute(
                wintypes.HWND(window_id), wintypes.DWORD(attribute), ctypes.byref(data), ctypes.sizeof(data)
            )

        # Dark mode title bar: attribute 20 on Windows 10 20H1 and later, 19 before that.
        set_attribute(20, 1)
        set_attribute(19, 1)
        # Windows 11 only: exact caption, text and border colours (COLORREF is 0x00BBGGRR).
        set_attribute(35, _colorref(caption))
        set_attribute(36, _colorref(text))
        set_attribute(34, _colorref(caption))
    except (AttributeError, OSError):
        pass


def _colorref(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    red, green, blue = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return (blue << 16) | (green << 8) | red
