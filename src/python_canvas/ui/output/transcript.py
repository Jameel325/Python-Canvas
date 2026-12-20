"""The text of one run: what the program printed and what the learner typed."""

from __future__ import annotations

import re

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QSizePolicy, QTextEdit, QWidget

from python_canvas.theme import CODE_FAMILY, UI_FAMILY, Colors, Sizes, code_font
from python_canvas.ui.text_view import SpacedTextEdit

OUTPUT = "stdout"
ERROR = "stderr"
PROMPT = "prompt"
INPUT = "input"
NOTE = "note"

#: Older lines are dropped once a run has printed this many.
MAX_LINES = 5000

_ANSI_ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)")


def _format(color: str, bold: bool = False, italic: bool = False, family: str = CODE_FAMILY) -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setForeground(QColor(color))
    text_format.setFontFamilies([family])
    if bold:
        text_format.setFontWeight(QFont.Weight.Bold)
    if italic:
        text_format.setFontItalic(True)
    return text_format


FORMATS = {
    OUTPUT: _format(Colors.OUTPUT_TEXT),
    ERROR: _format("#E8899A"),
    PROMPT: _format("#5D5A78"),
    INPUT: _format(Colors.VIOLET_SOFT, bold=True),
    NOTE: _format(Colors.TEXT_MUTED, family=UI_FAMILY),
}


class Transcript(SpacedTextEdit):
    """Read-only, wrapping text that grows with its content.

    Text arrives in small pieces while a program runs. It is collected and
    added a few times per second, which keeps the window responsive even for
    programs that print in a tight loop.
    """

    FLUSH_MS = 30
    #: Taller output scrolls inside the transcript, so what follows stays in reach.
    MAX_HEIGHT = 380

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(code_font(Sizes.OUTPUT_FONT), Sizes.OUTPUT_LINE, parent)
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(self.wordWrapMode().WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.document().setMaximumBlockCount(MAX_LINES)
        self.document().setDocumentMargin(0)
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self._pending: list[tuple[str, str]] = []
        self._newline_pending = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.FLUSH_MS)
        self._timer.timeout.connect(self.flush)
        self.document().documentLayout().documentSizeChanged.connect(lambda _size: self.updateGeometry())

    # -- Adding text -------------------------------------------------------------

    def append(self, text: str, kind: str = OUTPUT) -> None:
        """Add *text* printed by the program (*kind* is ``"stdout"`` or ``"stderr"``)."""
        if text:
            self._pending.append((kind, text))
            if not self._timer.isActive():
                self._timer.start()

    def append_prompt(self, prompt: str) -> None:
        self.append(prompt, PROMPT)

    def append_input(self, text: str) -> None:
        """Show what the learner typed, followed by the Enter they pressed."""
        self.append(text + "\n", INPUT)

    def append_note(self, text: str) -> None:
        """Add a calm note from Python Canvas, such as "Program stopped", on a line of its own."""
        self._pending.append((NOTE, text))
        self.flush()

    def flush(self) -> None:
        """Add all waiting text now."""
        self._timer.stop()
        if not self._pending:
            return
        bar = self.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 4
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.beginEditBlock()
        for kind, text in self._pending:
            if kind == NOTE:
                self._insert_note(cursor, text)
            else:
                self._insert(cursor, text, FORMATS.get(kind, FORMATS[OUTPUT]))
        cursor.endEditBlock()
        self._pending.clear()
        if follow:
            bar.setValue(bar.maximum())

    def _insert(self, cursor: QTextCursor, text: str, text_format: QTextCharFormat) -> None:
        text = _ANSI_ESCAPES.sub("", text)
        if self._newline_pending and text:
            cursor.insertText("\n", text_format)
            self._newline_pending = False
        # A final line break is held back until more text arrives, so the
        # transcript doesn't end with an empty line.
        if text.endswith("\n"):
            text = text[:-1]
            self._newline_pending = True
        for number, part in enumerate(text.split("\r")):
            if number > 0:
                # A carriage return goes back to the start of the line, which
                # is how progress counters overwrite themselves.
                cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            if part:
                cursor.insertText(part, text_format)

    def _insert_note(self, cursor: QTextCursor, text: str) -> None:
        if self._newline_pending or cursor.block().text():
            cursor.insertText("\n", FORMATS[NOTE])
        self._newline_pending = False
        cursor.insertText(text, FORMATS[NOTE])
        self._newline_pending = True

    def reset(self) -> None:
        """Remove everything, including text still waiting to be shown."""
        self._timer.stop()
        self._pending.clear()
        self._newline_pending = False
        self.clear()
        self.apply_spacing()

    def plain_text(self) -> str:
        """Everything shown so far (used by tests)."""
        self.flush()
        return self.toPlainText()

    # -- Size --------------------------------------------------------------------

    def sizeHint(self) -> QSize:  # noqa: N802
        height = int(self.document().size().height()) + 2
        return QSize(super().sizeHint().width(), min(max(height, Sizes.OUTPUT_LINE), self.MAX_HEIGHT))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(80, Sizes.OUTPUT_LINE * 2)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.updateGeometry()
