"""A text view with roomy, evenly spaced lines.

The design uses generous line spacing for code and program output. Qt's
plain-text editor can't change line spacing, so :class:`SpacedTextEdit`
builds on ``QTextEdit`` instead:

* Every paragraph gets the same top and bottom margin. Qt merges the margins
  of neighbouring paragraphs, so each gap between two lines is exactly one
  margin, and the text sits in the middle of its line.
* Qt only highlights a selection behind the text itself, which would leave
  stripes between selected lines. The view therefore paints selections, the
  current line and any marked lines itself, as full-height bands.
* Mouse positions are nudged to the middle of the line they visually belong
  to, so a click anywhere in a line's band lands on that line.
"""

from __future__ import annotations

from collections.abc import Iterator

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPalette,
    QTextBlock,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
    QTextLayout,
)
from PySide6.QtWidgets import QFrame, QTextEdit, QWidget

from python_canvas.theme import Colors


def measure_line_height(font: QFont) -> float:
    """The height Qt gives one line of text in *font*.

    This can differ slightly from the font's own metrics because Qt rounds
    line boxes, so it is measured with a real text layout.
    """
    layout = QTextLayout("Xg", font)
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    height = line.height() if line.isValid() else QFontMetricsF(font).height()
    return height


class SpacedTextEdit(QTextEdit):
    """``QTextEdit`` for plain text with evenly spaced lines (see module docs)."""

    def __init__(self, font: QFont, line_height: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._line_height = line_height
        self._text_height = measure_line_height(font)
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        self.setFont(font)

        palette = self.palette()
        palette.setBrush(QPalette.ColorRole.Base, QBrush(Qt.BrushStyle.NoBrush))
        palette.setBrush(QPalette.ColorRole.Window, QBrush(Qt.BrushStyle.NoBrush))
        # Qt's own selection is made invisible; the view paints its own bands.
        # A "no brush" highlighted-text colour keeps syntax colours visible
        # inside a selection.
        palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 0, 0, 0))
        palette.setBrush(QPalette.ColorRole.HighlightedText, QBrush(Qt.BrushStyle.NoBrush))
        self.setPalette(palette)
        self.selection_color = QColor(Colors.SELECTION)

        self.selectionChanged.connect(self.viewport().update)
        self.cursorPositionChanged.connect(self.viewport().update)
        self.prepare_document(self.document())

    # -- Spacing ---------------------------------------------------------------

    @property
    def line_gap(self) -> float:
        """Extra space between two lines of text, in pixels."""
        return max(self._line_height - self._text_height, 0.0)

    def prepare_document(self, document: QTextDocument) -> None:
        """Give *document* this view's font, tab width and line spacing."""
        document.setDefaultFont(self.font())
        document.setDocumentMargin(4)
        option = document.defaultTextOption()
        option.setTabStopDistance(QFontMetricsF(self.font()).horizontalAdvance(" ") * 4)
        document.setDefaultTextOption(option)
        self.apply_spacing(document)

    def apply_spacing(self, document: QTextDocument | None = None) -> None:
        """Set the paragraph margins that create the line spacing.

        This changes formatting only, so it is kept out of the undo history
        and does not mark the document as edited.
        """
        document = document or self.document()
        was_modified = document.isModified()
        undo_enabled = document.isUndoRedoEnabled()
        document.setUndoRedoEnabled(False)
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.SelectionType.Document)
        block_format = QTextBlockFormat()
        block_format.setTopMargin(self.line_gap)
        block_format.setBottomMargin(self.line_gap)
        cursor.mergeBlockFormat(block_format)
        document.setUndoRedoEnabled(undo_enabled)
        document.setModified(was_modified)

    def setPlainText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        super().setPlainText(text)
        self.apply_spacing()

    # -- Geometry helpers ------------------------------------------------------

    def text_rect(self, block: QTextBlock) -> QRectF:
        """Where the text of *block* is drawn, in viewport coordinates. A
        block that wraps onto several lines covers all of them."""
        layout = block.layout()
        if layout is None or layout.lineCount() == 0:
            cursor = QTextCursor(block)
            return QRectF(self.cursorRect(cursor))
        first = layout.lineAt(0)
        last = layout.lineAt(layout.lineCount() - 1)
        origin = layout.position()
        x = origin.x() + first.x() - self.horizontalScrollBar().value()
        y = origin.y() + first.y() - self.verticalScrollBar().value()
        width = max(layout.lineAt(i).naturalTextWidth() for i in range(layout.lineCount()))
        return QRectF(x, y, width, last.y() + last.height() - first.y())

    def line_rects(self, block: QTextBlock) -> list[tuple[int, int, QRectF]]:
        """Each visual line of *block* as ``(start, end, rect)``: the character
        range within the block and the line's band in viewport coordinates.
        The first and last lines reach half a gap above and below the text."""
        layout = block.layout()
        if layout is None or layout.lineCount() == 0:
            return [(0, 0, self.band(block))]
        origin = layout.position()
        scroll_y = self.verticalScrollBar().value()
        half_gap = self.line_gap / 2
        count = layout.lineCount()
        rects = []
        for index in range(count):
            line = layout.lineAt(index)
            top = origin.y() + line.y() - scroll_y
            bottom = top + line.height()
            if index == 0:
                top -= half_gap
            if index == count - 1:
                bottom += half_gap
            start = line.textStart()
            rects.append((start, start + line.textLength(), QRectF(0, top, self.viewport().width(), bottom - top)))
        return rects

    def band(self, block: QTextBlock) -> QRectF:
        """The full-height band of a line, from half a gap above its text to
        half a gap below, across the whole width of the view."""
        rect = self.text_rect(block)
        half_gap = self.line_gap / 2
        return QRectF(0, rect.top() - half_gap, self.viewport().width(), rect.height() + self.line_gap)

    def x_for(self, block: QTextBlock, index: int) -> float:
        """The x position of the gap before character *index* of *block*."""
        layout = block.layout()
        if layout is None or layout.lineCount() == 0:
            return 0.0
        index = max(0, min(index, block.length() - 1))
        line = layout.lineForTextPosition(index)
        if not line.isValid():
            line = layout.lineAt(layout.lineCount() - 1)
        x, _ = line.cursorToX(index)
        return layout.position().x() + x - self.horizontalScrollBar().value()

    def visible_blocks(self) -> Iterator[tuple[QTextBlock, QRectF]]:
        """The lines currently on screen, each with its band."""
        block = self.cursorForPosition(self.viewport().rect().topLeft()).block()
        if block.previous().isValid():
            block = block.previous()
        bottom = self.viewport().height() + self._line_height
        while block.isValid():
            if block.isVisible():
                band = self.band(block)
                if band.top() > bottom:
                    break
                yield block, band
            block = block.next()

    # -- Painting --------------------------------------------------------------

    def paint_line_backgrounds(self, painter: QPainter) -> None:
        """Hook for subclasses: paint bands behind lines before the text is drawn."""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self.viewport())
        self.paint_line_backgrounds(painter)
        self._paint_selection(painter)
        painter.end()
        super().paintEvent(event)

    def _paint_selection(self, painter: QPainter) -> None:
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        newline_width = QFontMetricsF(self.font()).horizontalAdvance(" ") * 0.6
        scroll_x = self.horizontalScrollBar().value()
        for block, _band in self.visible_blocks():
            block_start = block.position()
            block_end = block_start + block.length() - 1
            if block_end < start or block_start > end:
                continue
            layout = block.layout()
            if layout is None:
                continue
            origin_x = layout.position().x() - scroll_x
            lines = self.line_rects(block)
            for number, (line_start, line_end, rect) in enumerate(lines):
                selected_from = max(start - block_start, line_start)
                selected_to = min(end - block_start, line_end)
                if selected_to < selected_from or number >= layout.lineCount():
                    continue
                line = layout.lineAt(number)
                left = origin_x + line.cursorToX(selected_from)[0]
                right = origin_x + line.cursorToX(selected_to)[0]
                if end - block_start > line_end:
                    # The selection carries on past this line: fill to its end,
                    # plus a little extra for the line break itself.
                    right = origin_x + line.x() + line.naturalTextWidth()
                    if number == len(lines) - 1:
                        right += newline_width
                if right > left:
                    painter.fillRect(QRectF(left, rect.top(), right - left, rect.height()), self.selection_color)

    # -- Mouse -----------------------------------------------------------------

    def _mapped(self, event: QMouseEvent) -> QMouseEvent:
        """Move the event's y position to the middle of the line whose band
        contains it, so Qt picks the line the learner pointed at."""
        position = event.position()
        block = self.cursorForPosition(position.toPoint()).block()
        for candidate in (block.previous(), block, block.next()):
            if not candidate.isValid() or not candidate.isVisible():
                continue
            for _start, _end, rect in self.line_rects(candidate):
                if rect.top() <= position.y() < rect.bottom():
                    text = self.text_rect(candidate)
                    # Aim for the middle of the visual line's text.
                    y = min(max(position.y(), text.top() + 1), text.bottom() - 1)
                    return QMouseEvent(
                        event.type(),
                        QPointF(position.x(), y),
                        event.globalPosition(),
                        event.button(),
                        event.buttons(),
                        event.modifiers(),
                    )
        return event

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        super().mousePressEvent(self._mapped(event))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        super().mouseMoveEvent(self._mapped(event))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        super().mouseReleaseEvent(self._mapped(event))

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        super().mouseDoubleClickEvent(self._mapped(event))
