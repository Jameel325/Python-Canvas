"""Reusable widgets that give Python Canvas its look.

Most of these paint themselves with ``QPainter`` instead of relying on style
sheets, because the design uses gradients, soft glows and pill shapes that
style sheets can't express.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QWidget,
)

from python_canvas.resources import logo_svg, render_svg
from python_canvas.theme import Colors, Sizes, ui_font
from python_canvas.ui import icons


def _antialiased(painter: QPainter) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)


class Card(QFrame):
    """A floating rounded card on the canvas (the file list, editor and output)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)


class CanvasBackground(QWidget):
    """The dotted dark canvas behind the cards, with two soft colour glows and
    a gentle shadow under each card.

    The background is drawn once into a cached picture and only redrawn when
    the window size or the card positions change.
    """

    DOT_SPACING = 22

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._cards: list[QWidget] = []
        self._cache: QPixmap | None = None
        self._cache_key: tuple | None = None

    def set_cards(self, cards: list[QWidget]) -> None:
        self._cards = cards
        for card in cards:
            card.installEventFilter(self)
        self.invalidate()

    def invalidate(self) -> None:
        self._cache_key = None
        self.update()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt naming)
        if event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self.invalidate()
        return False

    def _card_rects(self) -> list[QRectF]:
        rects = []
        for card in self._cards:
            if card.isVisible():
                top_left = card.mapTo(self, card.rect().topLeft())
                rects.append(QRectF(top_left.x(), top_left.y(), card.width(), card.height()))
        return rects

    def paintEvent(self, event) -> None:  # noqa: N802
        ratio = self.devicePixelRatioF()
        rects = self._card_rects()
        key = (self.width(), self.height(), ratio, tuple((r.x(), r.y(), r.width(), r.height()) for r in rects))
        if self._cache is None or key != self._cache_key:
            self._cache = self._render(ratio, rects)
            self._cache_key = key
        painter = QPainter(self)
        painter.drawPixmap(QRectF(event.rect()), self._cache, self._scaled(event.rect(), ratio))
        painter.end()

    @staticmethod
    def _scaled(rect, ratio: float) -> QRectF:
        return QRectF(rect.x() * ratio, rect.y() * ratio, rect.width() * ratio, rect.height() * ratio)

    def _render(self, ratio: float, card_rects: list[QRectF]) -> QPixmap:
        width, height = max(self.width(), 1), max(self.height(), 1)
        pixmap = QPixmap(round(width * ratio), round(height * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(QColor(Colors.CANVAS))
        painter = QPainter(pixmap)
        _antialiased(painter)
        self._paint_glow(painter, width, height, QPointF(0.06 * width, -0.12 * height), 900, 560, Colors.GLOW_VIOLET)
        self._paint_glow(painter, width, height, QPointF(1.06 * width, 1.12 * height), 820, 560, Colors.GLOW_CORAL)
        painter.fillRect(QRectF(0, 0, width, height), self._dot_brush(ratio))
        for rect in card_rects:
            self._paint_shadow(painter, rect)
        painter.end()
        return pixmap

    @staticmethod
    def _paint_glow(painter, width, height, center: QPointF, rx: float, ry: float, color: QColor) -> None:
        gradient = QRadialGradient(QPointF(0, 0), 1.0)
        gradient.setColorAt(0.0, color)
        faded = QColor(color)
        faded.setAlpha(0)
        gradient.setColorAt(0.6, faded)
        gradient.setColorAt(1.0, faded)
        painter.save()
        painter.translate(center)
        painter.scale(rx, ry)
        painter.fillRect(QRectF(-center.x() / rx, -center.y() / ry, width / rx, height / ry), QBrush(gradient))
        painter.restore()

    def _dot_brush(self, ratio: float) -> QBrush:
        spacing = self.DOT_SPACING
        tile = QPixmap(round(spacing * ratio), round(spacing * ratio))
        tile.setDevicePixelRatio(ratio)
        tile.fill(Qt.GlobalColor.transparent)
        painter = QPainter(tile)
        _antialiased(painter)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Colors.CANVAS_DOT)
        painter.drawEllipse(QPointF(spacing / 2, spacing / 2), 1.15, 1.15)
        painter.end()
        return QBrush(tile)

    @staticmethod
    def _paint_shadow(painter: QPainter, rect: QRectF) -> None:
        # A soft shadow mostly visible below the card, built from a few
        # layered rounded rectangles with fading opacity.
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        base = rect.adjusted(14, 30, -14, 8)
        layers = 10
        for step in range(layers, 0, -1):
            grow = step * 2.6
            alpha = int(46 * (1 - step / (layers + 1)) ** 1.6)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(base.adjusted(-grow, -grow, grow, grow), 28 + grow, 28 + grow)
        painter.restore()


class PaintedButton(QAbstractButton):
    """Base class for self-painted buttons that react to hover and press."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._hovered = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
        super().changeEvent(event)

    @property
    def hovered(self) -> bool:
        return self._hovered and self.isEnabled()


class RunButton(PaintedButton):
    """The coral "Run F5" button with a soft glow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText("Run")
        self.setToolTip("Run this file (F5)")
        self._font = ui_font(15, QFont.Weight.Bold)
        self._badge_font = ui_font(11, QFont.Weight.Medium)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        glow = QGraphicsDropShadowEffect(self)
        glow.setColor(QColor(255, 95, 126, 150))
        glow.setBlurRadius(26)
        glow.setOffset(0, 8)
        self.setGraphicsEffect(glow)
        self._glow = glow

    def sizeHint(self) -> QSize:  # noqa: N802
        text_width = QFontMetrics(self._font).horizontalAdvance("Run")
        badge_width = QFontMetrics(self._badge_font).horizontalAdvance("F5") + 12
        return QSize(17 + 13 + 10 + text_width + 10 + badge_width + 18, 42)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange:
            self._glow.setEnabled(self.isEnabled())
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2
        if self.isEnabled():
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            start, end = QColor(Colors.ORANGE), QColor(Colors.PINK)
            if self.isDown():
                start, end = start.darker(110), end.darker(110)
            elif self.hovered:
                start, end = start.lighter(108), end.lighter(108)
            gradient.setColorAt(0, start)
            gradient.setColorAt(1, end)
            painter.setBrush(gradient)
            text_color = QColor("#FFFFFF")
        else:
            painter.setBrush(QColor(Colors.SURFACE))
            text_color = QColor(Colors.TEXT_GHOST)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, radius, radius)

        x = 17.0
        center_y = rect.center().y()
        play = icons.pixmap("play", text_color.name(), 13, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(x, center_y - 6.5), play)
        x += 13 + 10
        painter.setFont(self._font)
        painter.setPen(text_color)
        text_width = QFontMetrics(self._font).horizontalAdvance("Run")
        painter.drawText(QRectF(x, 0, text_width + 2, rect.height()), Qt.AlignmentFlag.AlignVCenter, "Run")
        x += text_width + 10
        badge_width = QFontMetrics(self._badge_font).horizontalAdvance("F5") + 12
        badge = QRectF(x, center_y - 9, badge_width, 18)
        painter.setBrush(QColor(255, 255, 255, 61 if self.isEnabled() else 18))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge, 6, 6)
        painter.setFont(self._badge_font)
        painter.setPen(text_color)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "F5")
        painter.end()


class StopButton(PaintedButton):
    """The "Stop" button. Quiet grey while nothing runs, coral while a program runs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText("Stop")
        self.setToolTip("Stop the running program (Shift+F5)")
        self._font = ui_font(14, QFont.Weight.Medium)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(15 + 10 + 8 + QFontMetrics(self._font).horizontalAdvance("Stop") + 15, 42)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2
        if self.isEnabled():
            background = QColor(255, 95, 126, 52 if self.hovered else 34)
            painter.setPen(QPen(QColor(255, 95, 126, 80), 1))
            text_color = QColor(Colors.ROSE)
            icon_color = Colors.CORAL
        else:
            background = QColor(Colors.SURFACE)
            painter.setPen(Qt.PenStyle.NoPen)
            text_color = QColor(Colors.TEXT_GHOST)
            icon_color = Colors.TEXT_GHOST
        painter.setBrush(background)
        painter.drawRoundedRect(rect, radius, radius)
        stop = icons.pixmap("stop", icon_color, 10, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(15, rect.center().y() - 5), stop)
        painter.setFont(self._font)
        painter.setPen(text_color)
        painter.drawText(QRectF(15 + 10 + 8, 0, rect.width(), rect.height()), Qt.AlignmentFlag.AlignVCenter, "Stop")
        painter.end()


class RoundIconButton(PaintedButton):
    """The round violet button with a plus, used to add files."""

    def __init__(self, icon_name: str = "plus", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self.setFixedSize(30, 30)
        glow = QGraphicsDropShadowEffect(self)
        glow.setColor(QColor(122, 111, 240, 140))
        glow.setBlurRadius(16)
        glow.setOffset(0, 5)
        self.setGraphicsEffect(glow)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        rect = QRectF(self.rect())
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        start, end = QColor(Colors.VIOLET_DEEP), QColor(Colors.LAVENDER)
        if self.isDown():
            start, end = start.darker(110), end.darker(110)
        elif self.hovered:
            start, end = start.lighter(110), end.lighter(110)
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(rect)
        glyph = icons.pixmap(self._icon_name, "#FFFFFF", 13, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(rect.center().x() - 6.5, rect.center().y() - 6.5), glyph)
        painter.end()


class SegmentedTabs(QWidget):
    """Pill-shaped tabs, like "Output | Terminal" in the output card."""

    current_changed = Signal(int)

    def __init__(self, labels: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._labels = labels
        self._current = 0
        self._hover = -1
        self._font = ui_font(14, QFont.Weight.Medium)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def _segments(self) -> list[QRectF]:
        metrics = QFontMetrics(self._font)
        x = 4.0
        rects = []
        for label in self._labels:
            width = metrics.horizontalAdvance(label) + 30
            rects.append(QRectF(x, 4, width, self.height() - 8))
            x += width + 6
        return rects

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self._font)
        width = 8 + sum(metrics.horizontalAdvance(label) + 30 for label in self._labels)
        width += 6 * (len(self._labels) - 1)
        return QSize(width, 40)

    def current_index(self) -> int:
        return self._current

    def set_current_index(self, index: int) -> None:
        if index != self._current and 0 <= index < len(self._labels):
            self._current = index
            self.update()
            self.current_changed.emit(index)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        hover = next((i for i, r in enumerate(self._segments()) if r.contains(event.position())), -1)
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        for index, rect in enumerate(self._segments()):
            if rect.contains(event.position()):
                self.set_current_index(index)
                return

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = -1 if event.key() == Qt.Key.Key_Left else 1
            self.set_current_index((self._current + step) % len(self._labels))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        outer = QRectF(self.rect())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Colors.SURFACE))
        painter.drawRoundedRect(outer, outer.height() / 2, outer.height() / 2)
        painter.setFont(self._font)
        for index, (rect, label) in enumerate(zip(self._segments(), self._labels, strict=True)):
            if index == self._current:
                painter.setBrush(QColor("#EDEBFA"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
                painter.setPen(QColor(Colors.CARD))
            else:
                painter.setPen(QColor(Colors.TEXT_SOFT if index == self._hover else Colors.TEXT_MUTED))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.end()


class ProjectChip(PaintedButton):
    """The rounded chip in the title area that shows the open folder.

    Clicking it lets the learner open a different folder.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._font = ui_font(13, QFont.Weight.Medium)
        self.setToolTip("Open a different folder (Ctrl+O)")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setText("Open a folder")

    def sizeHint(self) -> QSize:  # noqa: N802
        text_width = QFontMetrics(self._font).horizontalAdvance(self.text())
        return QSize(min(15 + 15 + 8 + text_width + 15, 420), 34)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setBrush(QColor(255, 255, 255, 18 if self.hovered else 10))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        folder = icons.pixmap("folder", Colors.VIOLET_BRIGHT, 15, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(15, rect.center().y() - 7.5), folder)
        painter.setFont(self._font)
        painter.setPen(QColor(Colors.TEXT_SOFT))
        metrics = QFontMetrics(self._font)
        text_rect = QRectF(15 + 15 + 8, 0, rect.width() - (15 + 15 + 8) - 12, rect.height())
        text = metrics.elidedText(self.text(), Qt.TextElideMode.ElideMiddle, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, text)
        painter.end()


class Brand(QWidget):
    """The logo mark and the "Python Canvas" name in the top-left corner."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(11)
        self._logo = QLabel(self)
        self._logo.setFixedSize(30, 30)
        layout.addWidget(self._logo)
        name = QLabel("Python Canvas", self)
        font = ui_font(16, QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -0.2)
        name.setFont(font)
        name.setStyleSheet(f"color: {Colors.TEXT_STRONG};")
        layout.addWidget(name)

    def showEvent(self, event) -> None:  # noqa: N802
        self._logo.setPixmap(render_svg(logo_svg(), QSize(30, 30), self.devicePixelRatioF()))
        super().showEvent(event)


class Dot(QWidget):
    """The small rounded square that marks file types in the design."""

    def __init__(self, color: str, size: int = 10, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        _antialiased(painter)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawRoundedRect(QRectF(self.rect()), 4, 4)
        painter.end()


def file_color(name: str, is_dir: bool = False) -> str:
    """The dot colour for a file in the file list and editor header."""
    if is_dir:
        return Colors.VIOLET_BRIGHT
    lower = name.lower()
    if lower.endswith((".py", ".pyw")):
        return Colors.VIOLET
    if lower.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".ico", ".webp")):
        return Colors.TEAL
    if lower.endswith((".txt", ".csv", ".json", ".md", ".toml", ".ini", ".cfg", ".log", ".xml", ".yaml", ".yml")):
        return Colors.PEACH
    return Colors.TEXT_FAINT


def rounded_rect_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def card_margins() -> int:
    """Outer margin around the three cards."""
    return Sizes.WINDOW_MARGIN
