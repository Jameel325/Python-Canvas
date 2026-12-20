"""Typing behaviour of the code editor."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QTextCursor

from python_canvas.ui.editor.code_editor import CodeEditor, dedented, expand_leading_tabs


@pytest.fixture
def editor(qtbot):
    widget = CodeEditor()
    qtbot.addWidget(widget)
    widget.resize(700, 500)
    widget.show()
    qtbot.waitExposed(widget)
    widget.setFocus()
    return widget


def type_text(qtbot, editor, text):
    for char in text:
        if char == "\n":
            qtbot.keyClick(editor, Qt.Key.Key_Return)
        else:
            qtbot.keyClicks(editor, char)


def move_to_end(editor):
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.End)
    editor.setTextCursor(cursor)


def test_enter_keeps_indentation_and_indents_after_a_colon(qtbot, editor):
    type_text(qtbot, editor, "while True:\nx = 1\ny = 2")
    assert editor.toPlainText() == "while True:\n    x = 1\n    y = 2"


def test_enter_after_return_moves_back_one_level(qtbot, editor):
    type_text(qtbot, editor, "def f():\nreturn 1\nprint(f())")
    assert editor.toPlainText() == "def f():\n    return 1\nprint(f())"


def test_colon_inside_a_comment_does_not_indent(qtbot, editor):
    type_text(qtbot, editor, "x = 1  # note:\ny")
    assert editor.toPlainText() == "x = 1  # note:\ny"


def test_tab_inserts_spaces_to_the_next_stop(qtbot, editor):
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText() == "    "
    editor.setPlainText("ab")
    move_to_end(editor)
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText() == "ab  "
    assert "\t" not in editor.toPlainText()


def test_tab_and_shift_tab_indent_selected_lines(qtbot, editor):
    editor.setPlainText("a = 1\nb = 2\n")
    editor.selectAll()
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText() == "    a = 1\n    b = 2\n"
    editor.selectAll()
    qtbot.keyClick(editor, Qt.Key.Key_Backtab)
    assert editor.toPlainText() == "a = 1\nb = 2\n"


def test_backspace_removes_a_whole_indent_level(qtbot, editor):
    editor.setPlainText("if x:\n        ")
    move_to_end(editor)
    qtbot.keyClick(editor, Qt.Key.Key_Backspace)
    assert editor.toPlainText() == "if x:\n    "


def test_paste_turns_leading_tabs_into_spaces(editor):
    data = QMimeData()
    data.setText("if x:\n\tprint(x)\r\n")
    editor.insertFromMimeData(data)
    assert editor.toPlainText() == "if x:\n    print(x)\n"


def test_helpers():
    assert dedented("        ") == "    "
    assert dedented("      ") == "    "
    assert dedented("  ") == ""
    assert expand_leading_tabs("\t\tx = '\t'") == "        x = '\t'"


def test_lines_are_evenly_spaced_and_text_sits_in_the_middle(editor):
    editor.setPlainText("one\ntwo\nthree\nfour")
    blocks = [editor.document().findBlockByNumber(i) for i in range(4)]
    tops = [editor.text_rect(block).top() for block in blocks]
    gaps = {round(b - a, 1) for a, b in zip(tops, tops[1:], strict=False)}
    assert len(gaps) == 1
    assert abs(gaps.pop() - 27) <= 1  # the design's line height
    # Each band is centred on its text and touches the next band.
    first, second = editor.band(blocks[0]), editor.band(blocks[1])
    assert abs(first.bottom() - second.top()) < 0.5
    text = editor.text_rect(blocks[1])
    assert abs((text.top() - second.top()) - (second.bottom() - text.bottom())) < 0.5


def test_click_in_the_gap_above_a_line_lands_on_that_line(qtbot, editor):
    editor.setPlainText("one\ntwo\nthree")
    block = editor.document().findBlockByNumber(1)
    band = editor.band(block)
    x = int(editor.x_for(block, 1))
    # A point just inside the top of the second line's band.
    qtbot.mouseClick(editor.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, int(band.top()) + 2))
    assert editor.textCursor().blockNumber() == 1


def test_error_mark_shows_and_clears_when_the_line_is_edited(qtbot, editor):
    editor.setPlainText("a = 1\nprint('x' + a)\n")
    editor.set_error_mark(2, 6, 13)
    assert editor.error_line == 2
    assert editor.error_columns == (6, 13)
    assert len(editor.extraSelections()) == 1
    # Editing another line keeps the mark...
    cursor = QTextCursor(editor.document().findBlockByNumber(0))
    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    cursor.insertText("0")
    assert editor.error_line == 2
    # ...editing the marked line clears it.
    cursor = QTextCursor(editor.document().findBlockByNumber(1))
    cursor.insertText("#")
    assert editor.error_line is None
    assert editor.extraSelections() == []


def test_go_to_line_moves_the_cursor(editor):
    editor.setPlainText("\n".join(f"x{i} = {i}" for i in range(200)))
    editor.go_to_line(150, 2)
    cursor = editor.textCursor()
    assert cursor.blockNumber() == 149
    assert cursor.positionInBlock() == 2
    assert editor.verticalScrollBar().value() > 0
