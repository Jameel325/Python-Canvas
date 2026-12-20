"""The code editor: line numbers, Python-aware indentation and error marks."""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QTextEdit, QWidget

from python_canvas.core import syntax
from python_canvas.theme import Colors, Sizes, code_font
from python_canvas.ui.text_view import SpacedTextEdit

INDENT = "    "
INDENT_WIDTH = len(INDENT)


class LineNumberArea(QWidget):
    """The strip of line numbers on the left of the editor."""

    def __init__(self, editor: CodeEditor) -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._editor.gutter_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._editor.paint_gutter(self)


class CodeEditor(SpacedTextEdit):
    """The Python code editor.

    * Pressing Enter keeps the indentation of the line, adds a level after a
      line ending in ``:`` and removes one after ``return``, ``break`` and
      similar lines.
    * Tab inserts spaces (never tab characters), Shift+Tab removes them, and
      Backspace in the indentation removes one level at a time.
    * Pasted code has its leading tab characters turned into spaces, which
      avoids "inconsistent use of tabs and spaces" errors.
    * :meth:`set_error_mark` highlights the line where an error happened.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(code_font(), Sizes.CODE_LINE, parent)
        self._gutter = LineNumberArea(self)
        self._error_line: int | None = None  # zero-based block number
        self._error_text = ""
        self._error_columns: tuple[int, int] | None = None
        self.setCursorWidth(2)
        self.setTabChangesFocus(False)
        self.setObjectName("codeEditor")
        self.verticalScrollBar().valueChanged.connect(self._gutter.update)
        self.cursorPositionChanged.connect(self._gutter.update)
        self._watch_document(self.document())
        self._update_gutter_width()

    # -- Documents ---------------------------------------------------------------

    def set_document(self, document: QTextDocument) -> None:
        """Show *document* (one open file) in the editor."""
        self.clear_error_mark()
        self.setDocument(document)
        self._watch_document(document)
        self._update_gutter_width()
        self.viewport().update()
        self._gutter.update()

    def _watch_document(self, document: QTextDocument) -> None:
        document.blockCountChanged.connect(self._update_gutter_width)
        document.contentsChanged.connect(self._check_error_mark)

    # -- Line numbers ------------------------------------------------------------

    def gutter_width(self) -> int:
        digits = max(2, len(str(self.document().blockCount())))
        char_width = QFontMetricsF(self.font()).horizontalAdvance("9")
        return max(60, int(digits * char_width + 38))

    def _update_gutter_width(self, *_args) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self._gutter.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        contents = self.contentsRect()
        self._gutter.setGeometry(QRect(contents.left(), contents.top(), self.gutter_width(), contents.height()))

    def paint_gutter(self, gutter: QWidget) -> None:
        painter = QPainter(gutter)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        normal_font = self.font()
        bold_font = QFont(normal_font)
        bold_font.setWeight(QFont.Weight.Bold)
        current = self.textCursor().blockNumber()
        width = gutter.width()
        for block, band in self.visible_blocks():
            number = block.blockNumber()
            text_rect = self.text_rect(block)
            if number == self._error_line:
                painter.fillRect(QRectF(0, band.top(), width, band.height()), self._error_gradient(0))
                painter.setFont(bold_font)
                painter.setPen(QColor(Colors.ERROR_LINE_NUMBER))
            else:
                painter.setFont(normal_font)
                is_current = number == current and self.hasFocus()
                painter.setPen(QColor(Colors.LINE_NUMBER_CURRENT if is_current else Colors.LINE_NUMBER))
            painter.drawText(
                QRectF(0, text_rect.top(), width - 22, text_rect.height()),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(number + 1),
            )
        painter.end()

    # -- Line backgrounds ----------------------------------------------------------

    def _error_gradient(self, x_offset: float) -> QLinearGradient:
        """The coral fade behind the error line. *x_offset* shifts it so the
        gutter and the text area form one continuous band."""
        total = self.gutter_width() + self.viewport().width()
        gradient = QLinearGradient(x_offset, 0, x_offset + total, 0)
        gradient.setColorAt(0.0, QColor(255, 110, 90, 43))
        gradient.setColorAt(0.6, QColor(255, 95, 126, 15))
        gradient.setColorAt(1.0, QColor(255, 95, 126, 0))
        return gradient

    def paint_line_backgrounds(self, painter: QPainter) -> None:
        cursor = self.textCursor()
        for block, band in self.visible_blocks():
            if block.blockNumber() == self._error_line:
                painter.fillRect(band, self._error_gradient(-self.gutter_width()))
            elif block == cursor.block() and not cursor.hasSelection() and self.hasFocus():
                painter.fillRect(band, Colors.CURRENT_LINE)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.viewport().update()
        self._gutter.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.viewport().update()
        self._gutter.update()

    # -- Error marks ---------------------------------------------------------------

    def set_error_mark(self, line: int, start_column: int | None = None, end_column: int | None = None) -> None:
        """Highlight *line* (counting from 1) and, if given, underline the
        characters from *start_column* to *end_column* (counting from 0)."""
        block = self.document().findBlockByNumber(line - 1)
        if not block.isValid():
            return
        self._error_line = line - 1
        self._error_text = block.text()
        selections = []
        text_length = len(block.text())
        if start_column is not None and end_column is not None:
            start_column = max(0, min(start_column, text_length))
            end_column = max(start_column, min(end_column, text_length))
            if end_column > start_column:
                underline = QTextEdit.ExtraSelection()
                cursor = QTextCursor(block)
                cursor.setPosition(block.position() + start_column)
                cursor.setPosition(block.position() + end_column, QTextCursor.MoveMode.KeepAnchor)
                underline.cursor = cursor
                text_format = QTextCharFormat()
                text_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
                text_format.setUnderlineColor(QColor(Colors.ERROR_UNDERLINE))
                underline.format = text_format
                selections.append(underline)
                self._error_columns = (start_column, end_column)
        self.setExtraSelections(selections)
        self.viewport().update()
        self._gutter.update()

    def clear_error_mark(self) -> None:
        if self._error_line is None:
            return
        self._error_line = None
        self._error_columns = None
        self.setExtraSelections([])
        self.viewport().update()
        self._gutter.update()

    @property
    def error_line(self) -> int | None:
        """The marked line, counting from 1, or ``None``."""
        return None if self._error_line is None else self._error_line + 1

    @property
    def error_columns(self) -> tuple[int, int] | None:
        return self._error_columns

    def _check_error_mark(self) -> None:
        # The mark disappears as soon as the marked line is edited.
        if self._error_line is None:
            return
        block = self.document().findBlockByNumber(self._error_line)
        if not block.isValid() or block.text() != self._error_text:
            self.clear_error_mark()

    # -- Moving around ---------------------------------------------------------------

    def go_to_line(self, line: int, column: int = 0) -> None:
        """Put the cursor on *line* (from 1) at *column* (from 0) and scroll it
        to the middle of the view."""
        block = self.document().findBlockByNumber(max(line - 1, 0))
        if not block.isValid():
            block = self.document().lastBlock()
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + max(0, min(column, block.length() - 1)))
        self.setTextCursor(cursor)
        band = self.band(block)
        scroll = self.verticalScrollBar()
        scroll.setValue(int(scroll.value() + band.center().y() - self.viewport().height() / 2))
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    # -- Typing ------------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        plain = modifiers == Qt.KeyboardModifier.NoModifier
        shift_only = modifiers == Qt.KeyboardModifier.ShiftModifier

        if key == Qt.Key.Key_Tab and plain:
            cursor = self.textCursor()
            if self._spans_lines(cursor):
                self._indent_selection(cursor)
            else:
                self._insert_soft_tab(cursor)
            return
        if key == Qt.Key.Key_Backtab or (key == Qt.Key.Key_Tab and shift_only):
            self._dedent_selection(self.textCursor())
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (plain or shift_only):
            self._new_line()
            return
        if key == Qt.Key.Key_Backspace and plain and self._soft_backspace():
            return
        if key == Qt.Key.Key_Home and (plain or shift_only):
            self._smart_home(shift_only)
            return
        super().keyPressEvent(event)

    @staticmethod
    def _spans_lines(cursor: QTextCursor) -> bool:
        if not cursor.hasSelection():
            return False
        document = cursor.document()
        return document.findBlock(cursor.selectionStart()) != document.findBlock(cursor.selectionEnd())

    def _insert_soft_tab(self, cursor: QTextCursor) -> None:
        column = cursor.positionInBlock()
        cursor.insertText(" " * (INDENT_WIDTH - column % INDENT_WIDTH))
        self.setTextCursor(cursor)

    def _selected_blocks(self, cursor: QTextCursor):
        document = cursor.document()
        first = document.findBlock(cursor.selectionStart())
        last = document.findBlock(cursor.selectionEnd())
        # A selection ending at the very start of a line doesn't include it.
        if last != first and cursor.selectionEnd() == last.position():
            last = last.previous()
        block = first
        while block.isValid():
            yield block
            if block == last:
                break
            block = block.next()

    def _indent_selection(self, cursor: QTextCursor) -> None:
        edit = QTextCursor(cursor)
        edit.beginEditBlock()
        for block in list(self._selected_blocks(cursor)):
            if block.text().strip():
                line = QTextCursor(block)
                line.insertText(INDENT)
        edit.endEditBlock()

    def _dedent_selection(self, cursor: QTextCursor) -> None:
        edit = QTextCursor(cursor)
        edit.beginEditBlock()
        for block in list(self._selected_blocks(cursor)):
            text = block.text()
            remove = 0
            while remove < INDENT_WIDTH and remove < len(text) and text[remove] == " ":
                remove += 1
            if remove == 0 and text.startswith("\t"):
                remove = 1
            if remove:
                line = QTextCursor(block)
                line.setPosition(block.position() + remove, QTextCursor.MoveMode.KeepAnchor)
                line.removeSelectedText()
        edit.endEditBlock()

    def _new_line(self) -> None:
        cursor = self.textCursor()
        block_text = cursor.block().text()
        before = block_text[: cursor.positionInBlock()]
        state = max(cursor.block().previous().userState(), 0) if cursor.block().previous().isValid() else 0
        if not before.strip():
            indent = before
        else:
            indent = block_text[: len(block_text) - len(block_text.lstrip(" \t"))]
            code = syntax.code_part(before, state).rstrip()
            if code.endswith(":") or syntax.open_bracket_balance(before, state) > 0:
                indent += INDENT
            elif syntax.ends_block(code):
                indent = dedented(indent)
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        cursor.insertText("\n" + indent)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _soft_backspace(self) -> bool:
        """Remove a whole indentation level when the cursor sits in the
        indentation. Returns True if it handled the key."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        column = cursor.positionInBlock()
        before = cursor.block().text()[:column]
        if column == 0 or before.strip(" ") or not before:
            return False
        remove = column % INDENT_WIDTH or INDENT_WIDTH
        cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, remove)
        cursor.removeSelectedText()
        self.setTextCursor(cursor)
        return True

    def _smart_home(self, keep_selection: bool) -> None:
        cursor = self.textCursor()
        text = cursor.block().text()
        first = len(text) - len(text.lstrip(" \t"))
        target = first if cursor.positionInBlock() != first else 0
        mode = QTextCursor.MoveMode.KeepAnchor if keep_selection else QTextCursor.MoveMode.MoveAnchor
        cursor.setPosition(cursor.block().position() + target, mode)
        self.setTextCursor(cursor)

    # -- Copy and paste ------------------------------------------------------------------

    def insertFromMimeData(self, source: QMimeData) -> None:  # noqa: N802
        if not source.hasText():
            return
        text = source.text().replace("\r\n", "\n").replace("\r", "\n")
        self.textCursor().insertText(expand_leading_tabs(text))
        self.ensureCursorVisible()

    def createMimeDataFromSelection(self) -> QMimeData:  # noqa: N802
        data = QMimeData()
        data.setText(self.textCursor().selection().toPlainText())
        return data


def dedented(indent: str) -> str:
    """*indent* moved one level to the left (to the previous multiple of 4)."""
    if indent.endswith("\t"):
        return indent[:-1]
    spaces = len(indent) - len(indent.rstrip(" "))
    remove = min(spaces, spaces % INDENT_WIDTH or INDENT_WIDTH)
    return indent[: len(indent) - remove]


def expand_leading_tabs(text: str) -> str:
    """Replace tab characters in each line's indentation with four spaces."""
    lines = []
    for line in text.split("\n"):
        stripped = line.lstrip(" \t")
        indent = line[: len(line) - len(stripped)]
        lines.append(indent.replace("\t", INDENT) + stripped)
    return "\n".join(lines)
