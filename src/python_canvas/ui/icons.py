"""Small line icons drawn from SVG.

Icons are stored as SVG text with ``currentColor`` so the same shape can be
drawn in any colour from the theme.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QPixmap

from python_canvas.resources import render_svg

_SVG = {
    "plus": '<svg viewBox="0 0 16 16"><path d="M8 2.5v11M2.5 8h11" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" fill="none"/></svg>',
    "folder": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linejoin="round"><path d="M1.8 3.8h4.4l1.5 1.7h6.5v7.7H1.8z"/></svg>',
    "folder-open": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linejoin="round"><path d="M1.8 12.9V3.8h4.4l1.5 1.7h5.2v1.8"/>'
    '<path d="M1.8 12.9l2.1-5.6h10.6l-2.1 5.6z"/></svg>',
    "check": '<svg viewBox="0 0 16 16"><path d="M3.2 8.6l3 3 6.6-7.2" fill="none" '
    'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "play": '<svg viewBox="0 0 16 16"><path d="M4 2.2v11.6L13.4 8z" fill="currentColor"/></svg>',
    "stop": '<svg viewBox="0 0 16 16"><rect x="2.5" y="2.5" width="11" height="11" rx="2" fill="currentColor"/></svg>',
    "bulb": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M8 1.6a4.4 4.4 0 0 0-2.6 7.9c.5.4.8 '
    '1 .8 1.6v.5h3.6v-.5c0-.6.3-1.2.8-1.6A4.4 4.4 0 0 0 8 1.6z"/><path d="M6.4 14.2h3.2"/></svg>',
    "chevron-right": '<svg viewBox="0 0 16 16"><path d="M6 3.5l4.5 4.5L6 12.5" fill="none" '
    'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "chevron-down": '<svg viewBox="0 0 16 16"><path d="M3.5 6l4.5 4.5L12.5 6" fill="none" '
    'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "cross": '<svg viewBox="0 0 16 16"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" fill="none" '
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    "terminal": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" '
    'stroke-linecap="round" stroke-linejoin="round"><rect x="1.5" y="2.5" width="13" height="11" '
    'rx="2.5"/><path d="M4.5 6.2l2.2 1.8-2.2 1.8M8.5 10.3h3"/></svg>',
    "file": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" '
    'stroke-linejoin="round"><path d="M3.5 1.8h5.6l3.4 3.4v9H3.5z"/><path d="M9 1.8v3.6h3.5"/></svg>',
    "warning": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M8 2.2l6.2 11H1.8z"/>'
    '<path d="M8 6.5v3"/><path d="M8 11.6v.1"/></svg>',
    "box": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" '
    'stroke-linejoin="round"><path d="M8 1.6l6 3.2v6.4l-6 3.2-6-3.2V4.8z"/>'
    '<path d="M2 4.8l6 3.2 6-3.2M8 8v6.4"/></svg>',
    "gear": '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round">'
    '<circle cx="8" cy="8" r="2.3"/><path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4'
    'M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4"/></svg>',
    "sparkle": '<svg viewBox="0 0 16 16"><path d="M8 1.8l1.5 4.7 4.7 1.5-4.7 1.5L8 14.2 6.5 9.5 1.8 '
    '8l4.7-1.5z" fill="currentColor"/></svg>',
}


def svg(name: str, color: str) -> str:
    """The SVG text of icon *name*, drawn in *color*."""
    return _SVG[name].replace("currentColor", color)


@lru_cache(maxsize=256)
def pixmap(name: str, color: str, size: int, device_pixel_ratio: float = 2.0) -> QPixmap:
    """A sharp pixmap of icon *name* at *size* logical pixels."""
    return render_svg(svg(name, color), QSize(size, size), device_pixel_ratio)


def icon(name: str, color: str, size: int = 16) -> QIcon:
    """A ``QIcon`` of icon *name* for use in menus and buttons."""
    result = QIcon()
    result.addPixmap(pixmap(name, color, size))
    return result
