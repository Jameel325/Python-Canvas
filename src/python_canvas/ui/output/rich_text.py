"""Short explanatory text where parts in `backticks` appear as code labels.

The code labels are drawn as small rounded "chips", which plain Qt rich text
can't do, so they are inserted as custom inline objects.
"""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPyTextObject,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit, QWidget

from python_canvas.core import syntax
from python_canvas.theme import Syntax, code_font

CHIP_OBJECT = QTextFormat.ObjectTypes.UserObject + 1
CHIP_TEXT = QTextFormat.Property.UserProperty + 1

_PARTS = re.compile(r"`([^`]*)`")


def split_markup(text: str) -> list[tuple[bool, str]]:
    """``"a `b` c"`` becomes ``[(False, "a "), (True, "b"), (False, " c")]``."""
    parts: list[tuple[bool, str]] = []
    position = 0
    for match in _PARTS.finditer(text):
        if match.start() > position:
            parts.append((False, text[position : match.start()]))
        parts.append((True, match.group(1)))
        position = match.end()
    if position < len(text):
        parts.append((False, text[position:]))
    return parts


class CodeChip(QPyTextObject):
    """Draws one code label."""

    def __init__(self, font: QFont, text_color: str, background: QColor, parent=None) -> None:
        super().__init__(parent)
        self.font = font
        self.text_color = QColor(text_color)
        self.background = background

    def intrinsicSize(self, document, position, text_format) -> QSizeF:  # noqa: N802
        text = text_format.property(CHIP_TEXT) or ""
        metrics = QFontMetricsF(self.font)
        return QSizeF(metrics.horizontalAdvance(text) + 12, metrics.height() + 4)

    def drawObject(self, painter: QPainter, rect: QRectF, document, position, text_format) -> None:  # noqa: N802
        text = text_format.property(CHIP_TEXT) or ""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.background)
        painter.drawRoundedRect(rect, 6, 6)
        painter.setFont(self.font)
        painter.setPen(self.text_color)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()


class RichText(QTextEdit):
    """Read-only, wrapping text that is always exactly as tall as its content."""

    def __init__(
        self,
        font: QFont,
        color: str,
        line_height: int,
        chip_color: str,
        chip_background: QColor,
        chip_size: int = 13,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("background: transparent;")
        self.viewport().setAutoFillBackground(False)
        self.document().setDocumentMargin(0)
        self.document().setDefaultFont(font)
        self._color = QColor(color)
        self._line_height = line_height
        self._chip = CodeChip(code_font(chip_size), chip_color, chip_background, self)
        self.document().documentLayout().registerHandler(CHIP_OBJECT, self._chip)
        self.document().documentLayout().documentSizeChanged.connect(self._fit_height)
        self._markup = ""

    def set_markup(self, text: str) -> None:
        """Show *text*; parts in backticks become code chips."""
        self._markup = text
        self.clear()
        cursor = QTextCursor(self.document())
        block = QTextBlockFormat()
        block.setLineHeight(self._line_height, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        cursor.setBlockFormat(block)
        plain = QTextCharFormat()
        plain.setForeground(self._color)
        for is_code, part in split_markup(text):
            if is_code:
                chip = QTextCharFormat()
                chip.setObjectType(CHIP_OBJECT)
                chip.setProperty(CHIP_TEXT, part)
                chip.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
                cursor.insertText("\ufffc", chip)
            else:
                cursor.insertText(part, plain)
        self._fit_height()

    def markup(self) -> str:
        return self._markup

    def plain_text(self) -> str:
        """The text with code chips written in backticks (used by tests)."""
        return self._markup

    def _fit_height(self, *_args) -> None:
        self.document().setTextWidth(self.viewport().width() if self.viewport().width() > 0 else self.width())
        height = int(self.document().size().height()) + 2
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_height()


_KIND_COLORS = {
    syntax.COMMENT: Syntax.COMMENT,
    syntax.KEYWORD: Syntax.KEYWORD,
    syntax.BUILTIN: Syntax.BUILTIN,
    syntax.STRING: Syntax.STRING,
    syntax.BRACE: Syntax.STRING_BRACE,
    syntax.NUMBER: Syntax.NUMBER,
    syntax.OPERATOR: Syntax.OPERATOR,
    syntax.NAME: Syntax.NAME,
    syntax.DEFINITION: Syntax.DEFINITION,
    syntax.DECORATOR: Syntax.DECORATOR,
    syntax.SELF: Syntax.SELF,
}


def code_html(code: str) -> str:
    """Python code as HTML with the editor's syntax colours (for labels)."""
    rows = []
    state = syntax.NORMAL
    for line in code.split("\n"):
        tokens, state = syntax.tokenize(line, state)
        pieces, position = [], 0
        for start, length, kind in tokens:
            if start > position:
                pieces.append(_text(line[position:start]))
            color = _KIND_COLORS.get(kind, Syntax.NAME)
            weight = "font-weight:700;" if kind == syntax.KEYWORD else ""
            pieces.append(f'<span style="color:{color};{weight}">{_text(line[start : start + length])}</span>')
            position = start + length
        if position < len(line):
            pieces.append(_text(line[position:]))
        rows.append("".join(pieces))
    return f'<span style="color:{Syntax.NAME};">' + "<br>".join(rows) + "</span>"


def _text(text: str) -> str:
    """Escape text for HTML, keeping every space (code relies on them)."""
    return html.escape(text).replace(" ", "&nbsp;")
