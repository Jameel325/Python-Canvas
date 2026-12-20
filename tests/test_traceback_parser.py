"""Reading Python's traceback text (the fallback when no report arrives)."""

from __future__ import annotations

from python_canvas.errors.analysis import attach_source
from python_canvas.errors.explain import Context
from python_canvas.errors.traceback_parser import parse_traceback

TYPE_ERROR = """Traceback (most recent call last):
  File "/home/sam/guessing-game/main.py", line 19, in <module>
    print("You have " + tries + " tries left")
          ~~~~~~~~~~~~^~~~~~~
TypeError: can only concatenate str (not "int") to str
"""

SYNTAX_ERROR = """  File "/home/sam/game/main.py", line 2
    if x == 3
             ^
SyntaxError: expected ':'
"""

CHAINED = """Traceback (most recent call last):
  File "/p/main.py", line 2, in <module>
    int("abc")
ValueError: invalid literal for int() with base 10: 'abc'

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "/p/main.py", line 4, in <module>
    print(undefined)
          ^^^^^^^^^
NameError: name 'undefined' is not defined
"""

RECURSION = """Traceback (most recent call last):
  File "/p/main.py", line 3, in <module>
    countdown(5)
  File "/p/main.py", line 2, in countdown
    return countdown(n - 1)
  File "/p/main.py", line 2, in countdown
    return countdown(n - 1)
  [Previous line repeated 996 more times]
RecursionError: maximum recursion depth exceeded
"""


def test_normal_traceback():
    info = parse_traceback(TYPE_ERROR)
    assert info.type_name == "TypeError"
    assert info.message == 'can only concatenate str (not "int") to str'
    frame = info.frames[-1]
    assert (frame.file, frame.line, frame.name) == ("/home/sam/guessing-game/main.py", 19, "<module>")
    # Columns from the ~~~^~~~ line, relative to the line without indentation.
    assert frame.code[frame.column : frame.end_column] == '"You have " + tries'


def test_syntax_error_without_traceback_header():
    info = parse_traceback(SYNTAX_ERROR)
    assert info.type_name == "SyntaxError" and info.message == "expected ':'"
    assert info.frames == []
    assert info.syntax_location.line == 2
    assert info.syntax_location.code == "if x == 3"


def test_only_the_last_of_chained_errors_counts():
    info = parse_traceback(CHAINED)
    assert info.type_name == "NameError"
    assert [frame.line for frame in info.frames] == [4]


def test_repeated_lines_are_counted():
    info = parse_traceback(RECURSION)
    assert info.type_name == "RecursionError"
    assert info.repeated == 996
    assert info.frames[-1].name == "countdown"


def test_text_without_a_traceback_is_not_an_error():
    assert parse_traceback("") is None
    assert parse_traceback("Goodbye\n") is None


def test_columns_move_to_match_the_real_line(tmp_path):
    script = tmp_path / "main.py"
    script.write_text('if True:\n    print("You have " + tries)\n', encoding="utf-8")
    text = (
        "Traceback (most recent call last):\n"
        f'  File "{script}", line 2, in <module>\n'
        '    print("You have " + tries)\n'
        "          ~~~~~~~~~~~~^~~~~~~\n"
        'TypeError: can only concatenate str (not "int") to str\n'
    )
    info = parse_traceback(text)
    info.mark_user_frames(tmp_path)
    attach_source(info, Context(tmp_path, script))
    frame = info.frames[0]
    assert frame.user
    assert frame.code == '    print("You have " + tries)'
    assert frame.code[frame.column : frame.end_column] == '"You have " + tries'
