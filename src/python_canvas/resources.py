"""Access to the files bundled with the app: fonts and icons.

The files live in ``python_canvas/resources``. Loading them through this
module keeps paths working both when running from source and in a packaged
build.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QFontDatabase, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

RESOURCES = Path(__file__).resolve().parent / "resources"
FONTS = RESOURCES / "fonts"
ICONS = RESOURCES / "icons"

_FONT_FILES = (
    "Poppins-Regular.ttf",
    "Poppins-Medium.ttf",
    "Poppins-Bold.ttf",
    "DejaVuSansMono.ttf",
    "DejaVuSansMono-Bold.ttf",
    "DejaVuSansMono-Oblique.ttf",
    "DejaVuSansMono-BoldOblique.ttf",
)

_fonts_loaded = False


def load_fonts() -> None:
    """Register the bundled fonts with Qt. Safe to call more than once."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    for name in _FONT_FILES:
        QFontDatabase.addApplicationFont(str(FONTS / name))
    _fonts_loaded = True


@cache
def app_icon() -> QIcon:
    """The Python Canvas window and taskbar icon, in every bundled size."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addFile(str(ICONS / f"python-canvas-icon-{size}.png"), QSize(size, size))
    return icon


@cache
def logo_svg() -> bytes:
    """The paint-blob logo mark used inside the window."""
    return (ICONS / "python-canvas-mark.svg").read_bytes()


def render_svg(svg: bytes | str, size: QSize, device_pixel_ratio: float = 1.0) -> QPixmap:
    """Draw an SVG into a transparent pixmap that stays sharp on high-DPI screens."""
    if isinstance(svg, str):
        svg = svg.encode("utf-8")
    renderer = QSvgRenderer(QByteArray(svg))
    scale = max(device_pixel_ratio, 1.0)
    image = QImage(
        round(size.width() * scale),
        round(size.height() * scale),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, image.width(), image.height()))
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(scale)
    return pixmap
