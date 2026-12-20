"""Python syntax colours for the editor."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from python_canvas.core import syntax
from python_canvas.theme import Syntax


def _format(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setForeground(QColor(color))
    if bold:
        text_format.setFontWeight(QFont.Weight.Bold)
    if italic:
        text_format.setFontItalic(True)
    return text_format


FORMATS: dict[str, QTextCharFormat] = {
    syntax.COMMENT: _format(Syntax.COMMENT, italic=True),
    syntax.KEYWORD: _format(Syntax.KEYWORD, bold=True),
    syntax.BUILTIN: _format(Syntax.BUILTIN),
    syntax.STRING: _format(Syntax.STRING),
    syntax.BRACE: _format(Syntax.STRING_BRACE),
    syntax.NUMBER: _format(Syntax.NUMBER),
    syntax.OPERATOR: _format(Syntax.OPERATOR),
    syntax.NAME: _format(Syntax.NAME),
    syntax.DEFINITION: _format(Syntax.DEFINITION),
    syntax.DECORATOR: _format(Syntax.DECORATOR),
    syntax.SELF: _format(Syntax.SELF, italic=True),
}


class PythonHighlighter(QSyntaxHighlighter):
    """Colours Python code line by line using :func:`syntax.tokenize`."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt naming)
        state = self.previousBlockState()
        tokens, next_state = syntax.tokenize(text, state if state > 0 else syntax.NORMAL)
        for start, length, kind in tokens:
            text_format = FORMATS.get(kind)
            if text_format is not None:
                self.setFormat(start, length, text_format)
        self.setCurrentBlockState(next_state)
