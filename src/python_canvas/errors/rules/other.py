"""Other common errors: dividing by zero, missing files, runaway recursion."""

from __future__ import annotations

import difflib
import re
from pathlib import Path

from python_canvas.errors import fixes
from python_canvas.errors.describe import code
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import failing_part, line_of


@rule("ZeroDivisionError")
def divide_by_zero(info, context, location):
    part = failing_part(context, location)
    remainder = "%" in part and "/" not in part
    operator = "%" if remainder else ("//" if "//" in part else "/")
    zeros = [
        name
        for name, value in info.values.items()
        if value.get("type") in ("int", "float") and value.get("repr") in ("0", "0.0", "-0.0")
    ]
    title = "You can't take the remainder of dividing by zero" if remainder else "You can't divide by zero"
    if zeros:
        name = zeros[-1]
        body = (
            f"{code(name)} is 0, so {code(part.strip())} has no answer. Check that it isn't 0 first, "
            f"for example with {code('if ' + name + ' != 0:')}."
        )
    else:
        body = (
            f"The number after {code(operator)} is 0 here, and dividing by zero has no answer. "
            f"Check the value first, for example with an {code('if')} statement."
        )
    return Explanation(title, body)


def _missing_name(info) -> str | None:
    name = info.attributes.get("filename")
    if isinstance(name, str) and name:
        return name
    match = re.search(r"No such file or directory: '(.+)'", info.message)
    return match.group(1) if match else None


@rule("FileNotFoundError")
def file_not_found(info, context, location):
    name = _missing_name(info)
    if not name:
        return None
    folder = context.script.parent
    wanted = Path(name)
    target = wanted if wanted.is_absolute() else folder / wanted
    title = f"Python can't find {wanted.name}"
    where = code(folder.name) if folder.name else "this program's folder"
    body = f"Python looked for it in {where}, the folder this program is in, and it isn't there."
    fix = None
    line = line_of(context, location)
    if not target.parent.exists():
        missing = target.parent.relative_to(folder) if not wanted.is_absolute() else target.parent
        return Explanation(
            title,
            f"The folder {code(missing.as_posix() if isinstance(missing, Path) else missing)} doesn't exist. "
            "Create it first, or check the spelling of the folder's name.",
        )
    try:
        neighbours = [entry.name for entry in target.parent.iterdir() if entry.is_file()]
    except OSError:
        neighbours = []
    same_letters = [other for other in neighbours if other.lower() == wanted.name.lower()]
    close = same_letters or difflib.get_close_matches(wanted.name, neighbours, n=1, cutoff=0.7)
    elsewhere = [path for path in context.project_files() if path.name == wanted.name and path.parent != target.parent]
    if same_letters:
        body += f" There's a file called {code(same_letters[0])}; capital letters have to match exactly."
    elif close:
        body += f" Did you mean {code(close[0])}?"
    elif elsewhere:
        try:
            relative = elsewhere[0].relative_to(folder).as_posix()
        except ValueError:
            relative = str(elsewhere[0])
        body += f" There's a {code(wanted.name)} in another folder, so use {code(relative)} as the name."
        fix = fixes.checked(line.replace(name, relative, 1)) if name in line else None
    else:
        body += " Check the spelling, including capital letters and the ending, such as .txt."
    if close and name in line:
        fix = fixes.checked(line.replace(wanted.name, close[0], 1))
    return Explanation(title, body, fix=fix)


@rule("PermissionError")
def not_allowed(info, context, location):
    name = _missing_name(info) or "this file"
    shown = Path(name).name if name != "this file" else name
    return Explanation(
        f"Python isn't allowed to use {shown}",
        "Another program may have the file open (spreadsheet programs often lock their files), or the file may "
        "be read-only. Close other programs that use it and run again.",
    )


@rule("IsADirectoryError")
def folder_not_file(info, context, location):
    name = _missing_name(info) or "This"
    shown = Path(name).name
    return Explanation(
        f"{shown} is a folder, not a file",
        f"{code('open()')} works with files. To read a file inside that folder, include it in the name, like "
        f"{code(shown + '/data.txt')}.",
    )


@rule("RecursionError")
def runaway_recursion(info, context, location):
    function = location.name if location and location.name not in ("", "<module>") else None
    who = code(function + "()") if function else "A function"
    return Explanation(
        "A function keeps calling itself without stopping",
        f"{who} called itself over and over until Python stopped it. A function that calls itself needs a way "
        f"out: a check like {code('if n <= 0: return')} that ends the calls.",
    )


@rule("EOFError")
def input_ended(info, context, location):
    return Explanation(
        "input() didn't get anything",
        "The program was waiting for typing, but the input ended before anything arrived. Run the program again "
        "and type your answer in the box under the output.",
    )


@rule("AssertionError")
def assertion_failed(info, context, location):
    line = line_of(context, location).strip()
    shown = f"Here {code(line)} wasn't true" if line.startswith("assert") else "Here the condition wasn't true"
    return Explanation(
        "An assert check failed",
        f"{code('assert')} stops the program when its condition is False. {shown}, so check the values it uses.",
    )


@rule("UnicodeDecodeError")
def not_utf8(info, context, location):
    return Explanation(
        "This file isn't saved as UTF-8 text",
        "Python tried to read the file as UTF-8 text and found bytes that don't fit. If it's a text file, open it "
        f"with its encoding, for example {code('open(name, encoding=' + chr(34) + 'cp1252' + chr(34) + ')')}; "
        f"for pictures and other non-text files, use {code(chr(34) + 'rb' + chr(34))}.",
    )
