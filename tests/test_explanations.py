"""Every error on the starter list gets the right plain-English explanation.

Each case really runs a small broken program through the launcher with the
test runtime (Python 3.15 in CI), so the explanations are checked against
the exact messages that Python version produces.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from python_canvas.core.channel import MESSAGE, ChannelParser
from python_canvas.core.runner import LAUNCHER
from python_canvas.core.runtime import clean_environment
from python_canvas.errors import analyze

# name: (code, expected words in the title, expected fix or None, extra files)
CASES = {
    # SyntaxError: missing colon, unclosed bracket or quote, and friends
    "missing colon": ("x = 3\nif x == 3\n    print(x)\n", "colon is missing", "if x == 3:", {}),
    "bracket never closed": ("print('hello'\nx = 1\n", "never closed", "print('hello')", {}),
    "extra bracket": ("print('hi'))\n", "extra closing bracket", "print('hi')", {}),
    "brackets don't match": ("nums = [1, 2, 3)\n", "don't match", "nums = [1, 2, 3]", {}),
    "quote never closed": ('print("hello)\n', "closing quote", 'print("hello")', {}),
    "text block never closed": ('text = """hello\nworld\n', "never closed", None, {}),
    "missing comma": ("items = [1 2 3]\n", "comma", None, {}),
    "single equals": ("x = 5\nif x = 5:\n    print(x)\n", "==", "if x == 5:", {}),
    "print without brackets": ('print "hello"\n', "print needs brackets", 'print("hello")', {}),
    "curly quotes": ("print(\u201chello\u201d)\n", "curly quote", 'print("hello")', {}),
    "name starts with a number": ("2players = 4\n", "can't start with a number", "players2 = 4", {}),
    "keyword as a name": ("class = 5\n", "keeps for itself", "class_name = 5", {}),
    "return outside function": ("return 5\n", "only works inside a function", None, {}),
    # IndentationError and TabError
    "indent expected": ("if True:\nprint('hi')\n", "needs to be indented", "if True:\n    print('hi')", {}),
    "unexpected indent": ("x = 1\n    y = 2\n", "indented when it shouldn't be", None, {}),
    "unindent mismatch": ("if True:\n        x = 1\n    y = 2\n", "doesn't line up", None, {}),
    "tabs and spaces": ("if True:\n\tx = 1\n        y = 2\n", "Tabs and spaces", None, {}),
    # NameError: a typo, or used before it's created
    "name typo": ("pritn('hi')\n", "\u201cpritn\u201d", "print('hi')", {}),
    "forgot import": ("x = random.randint(1, 3)\n", "imported first", "import random", {}),
    "word without quotes": ("print(hello)\n", "\u201chello\u201d", 'print("hello")', {}),
    "used before created": ("print(total)\ntotal = 5\n", "\u201ctotal\u201d", None, {}),
    # TypeError: mixing text and numbers, wrong number of values, not callable
    "join text and number": ('tries = 2\nprint("You have " + tries + " tries left")\n',
                             "join text and a number", 'print(f"You have {tries} tries left")', {}),
    "maths on text": ('age = "20"\nprint(age - 1)\n', "text and a number", None, {}),
    "compare text and number": ('guess = "5"\nif guess < 7:\n    print(1)\n', "compare text with a number", None, {}),
    "too many values": ("def greet(name):\n    print(name)\ngreet('a', 'b')\n", "too many values", None, {}),
    "missing value": ("def greet(name, age):\n    print(name)\ngreet('a')\n", "needs a value", None, {}),
    "not callable": ("x = 5\nx(3)\n", "as if it were a function", None, {}),
    "builtin hidden": ("print = 5\nprint('hi')\n", "isn't a function any more", None, {}),
    "loop over number": ("for i in 5:\n    print(i)\n", "loop over a number", "for i in range(5):", {}),
    # ValueError
    "int of text": ('int("abc")\n', "isn't a whole number", None, {}),
    "int of decimal": ('int("3.5")\n', "isn't a whole number", None, {}),
    "float of text": ('float("abc")\n', "isn't a number", None, {}),
    "unpack": ("a, b = [1, 2, 3]\n", "more values than variables", None, {}),
    # IndexError, KeyError, AttributeError
    "index out of range": ("scores = [10, 20, 30]\nprint(scores[3])\n", "isn't in the list", None, {}),
    "key missing": ('person = {"Name": "Sam"}\nprint(person["name"])\n', "no key", 'print(person["Name"])', {}),
    "attribute typo": ("import random\nrandom.randit(1, 3)\n", "has no randit", "random.randint(1, 3)", {}),
    "list push": ("items = [1]\nitems.push(2)\n", "append", "items.append(2)", {}),
    "none from sort": ("items = [3, 1]\nitems = items.sort()\nitems.append(4)\n", "None", None, {}),
    # ZeroDivisionError
    "divide by zero": ("total = 10\ncount = 0\nprint(total / count)\n", "divide by zero", None, {}),
    # FileNotFoundError: wrong folder or a typo in the name
    "file missing": ('open("data.txt")\n', "can't find data.txt", None, {}),
    "file name case": ('open("data.txt")\n', "can't find data.txt", 'open("Data.txt")', {"Data.txt": "1"}),
    # ModuleNotFoundError: not installed, or a typo
    "package not installed": ("import requests_not_installed_here\n", "can't find a module", None, {}),
    "known package": ("import pygame\n", "isn't installed", None, {}),
    "own module typo": ("import helper\n", "no module called helper", "import helpers", {"helpers.py": "x = 1\n"}),
    "stdlib typo": ("import ranndom\n", "no module called ranndom", "import random", {}),
    # A file named like a module it imports
    "file hides module": ("import random\nprint(random.randint(1, 3))\n", "hiding", None, {"random.py": "x = 1\n"}),
    # UnboundLocalError and RecursionError
    "unbound local": ("count = 0\ndef add():\n    count = count + 1\nadd()\n", "\u201ccount\u201d", None, {}),
    "recursion": ("def countdown(n):\n    return countdown(n - 1)\ncountdown(5)\n", "calling itself", None, {}),
    # Errors outside the list get a general explanation
    "raised on purpose": ('raise ValueError("Age can\'t be negative")\n', "on purpose", None, {}),
    "custom error": ("class GameOver(Exception):\n    pass\ndef end():\n    raise GameOver\nend()\n",
                     "on purpose", None, {}),
    "unknown type": ("import json\njson.loads('{')\n", "stopped with JSONDecodeError", None, {}),
}  # fmt: skip


def ignores_letter_case(folder: Path) -> bool:
    """True on file systems such as Windows', where Data.txt and data.txt are the same file."""
    folder.mkdir(parents=True, exist_ok=True)
    probe = folder / "Case-Probe.txt"
    probe.write_text("", encoding="utf-8")
    try:
        return (folder / "case-probe.txt").exists()
    finally:
        probe.unlink()


def skip_if_case_cannot_matter(case: str, folder: Path) -> None:
    """A wrong-case file name is only a mistake where file names care about case."""
    if case == "file name case" and ignores_letter_case(folder):
        pytest.skip("this file system ignores letter case, so this mistake can't happen here")


def run_broken(runtime, folder: Path, code: str, extra: dict[str, str]):
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "main.py"
    script.write_text(code, encoding="utf-8")
    for name, text in extra.items():
        (folder / name).write_text(text, encoding="utf-8")
    environment = clean_environment()
    environment.update(PYTHON_CANVAS_CHANNEL="token", PYTHON_CANVAS_PROJECT=str(folder))
    completed = subprocess.run(
        [str(runtime.executable), "-u", "-X", "utf8", str(LAUNCHER), str(script)],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        input="",
        timeout=60,
    )
    report = next(
        (
            item.get("report")
            for kind, item in ChannelParser("token").feed(completed.stdout)
            if kind == MESSAGE and item.get("type") == "error"
        ),
        None,
    )
    return script, completed.stderr, report


@pytest.mark.parametrize("case", list(CASES))
def test_starter_list(case, runtime, tmp_path):
    skip_if_case_cannot_matter(case, tmp_path)
    code, title_words, expected_fix, extra = CASES[case]
    folder = tmp_path / "project"
    script, stderr, report = run_broken(runtime, folder, code, extra)
    assert report is not None, stderr
    info, explanation = analyze(stderr, report, folder, script)
    assert title_words.lower() in explanation.title.lower(), explanation
    assert explanation.body and explanation.python_says.startswith(info.type_name)
    assert explanation.line is not None, "every case points at a line"
    assert Path(explanation.file).name in ("main.py", "random.py")
    if expected_fix is not None:
        assert explanation.fix == expected_fix


@pytest.mark.parametrize(
    "case", ["missing colon", "join text and number", "name typo", "indent expected", "recursion", "file name case"]
)
def test_traceback_text_alone_is_enough(case, runtime, tmp_path):
    """Without the launcher's report, the printed traceback still gives the
    same explanation and location."""
    skip_if_case_cannot_matter(case, tmp_path)
    code, title_words, _fix, extra = CASES[case]
    folder = tmp_path / "project"
    script, stderr, report = run_broken(runtime, folder, code, extra)
    with_report = analyze(stderr, report, folder, script)[1]
    text_only = analyze(stderr, None, folder, script)[1]
    assert title_words.lower() in text_only.title.lower()
    assert (text_only.line, text_only.file) == (with_report.line, with_report.file)


def test_values_are_used_in_the_explanation(runtime, tmp_path):
    code = 'tries = 3\ntries = tries - 1\nprint("You have " + tries + " tries left")\n'
    script, stderr, report = run_broken(runtime, tmp_path / "game", code, {})
    _info, explanation = analyze(stderr, report, tmp_path / "game", script)
    assert explanation.body.startswith("`tries` is the number 2")
    assert explanation.alternative == "or use `str(tries)`"
    assert (explanation.line, explanation.column, explanation.end_column) == (3, 6, 25)


def test_errors_in_another_file_point_there(runtime, tmp_path):
    extra = {"helpers.py": "def show(n):\n    return 10 / n\n"}
    script, stderr, report = run_broken(runtime, tmp_path / "p", "import helpers\nhelpers.show(0)\n", extra)
    _info, explanation = analyze(stderr, report, tmp_path / "p", script)
    assert Path(explanation.file).name == "helpers.py" and explanation.line == 2
    assert "`n` is 0" in explanation.body


def test_finished_programs_are_not_explained(tmp_path):
    assert analyze("", None, tmp_path, tmp_path / "main.py") is None
