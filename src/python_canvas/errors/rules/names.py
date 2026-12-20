"""NameError and UnboundLocalError: names Python doesn't know (yet)."""

from __future__ import annotations

import difflib
import re

from python_canvas.errors import fixes
from python_canvas.errors.describe import code
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import assignments, line_of

#: Built-in functions beginners use often. Python's own "Did you mean"
#: suggestion is trusted when it points at one of these.
COMMON_BUILTINS = frozenset(
    {
        "print", "input", "len", "range", "int", "str", "float", "list", "dict", "set", "tuple", "bool",
        "sum", "min", "max", "abs", "round", "sorted", "reversed", "enumerate", "zip", "type", "open",
        "map", "filter", "any", "all", "isinstance", "chr", "ord", "format", "True", "False", "None",
    }
)  # fmt: skip


def _quoted(name: str) -> str:
    return f"\u201c{name}\u201d"


@rule("NameError")
def forgot_to_import(info, context, location):
    match = re.search(r"Did you forget to import '([\w.]+)'", info.message)
    if not match:
        return None
    module = match.group(1)
    return Explanation(
        f"{module} needs to be imported first",
        f"{code(module)} is a module that comes with Python, but a program has to import it before using it. "
        f"Add {code('import ' + module)} at the top of your file.",
        fix=f"import {module}",
    )


@rule("NameError")
def unknown_name(info, context, location):
    match = re.match(r"name '(\w+)' is not defined(?:\. Did you mean: '(\w+)'\?)?", info.message)
    if not match:
        return None
    name, suggestion = match.groups()
    line = line_of(context, location)
    column = location.column if location else None
    source = context.source(location.file) if location else context.script_source
    defined = assignments(source)
    title = f"Python doesn't know the name {_quoted(name)}"

    if suggestion and (suggestion in COMMON_BUILTINS or suggestion in defined):
        return Explanation(
            title,
            f"It looks like a typo for {code(suggestion)}. Names have to be spelled exactly the same "
            "everywhere, including capital letters.",
            fix=fixes.replace_word(line, name, suggestion, column),
        )

    same_letters = [other for other in defined if other.lower() == name.lower() and other != name]
    if same_letters:
        other = same_letters[0]
        return Explanation(
            title,
            f"Did you mean {code(other)}? Python treats capital and small letters as different, so "
            f"{code(name)} and {code(other)} are two different names.",
            fix=fixes.replace_word(line, name, other, column),
        )

    later = [number for number, _top in defined.get(name, []) if location and number > location.line]
    if later:
        return Explanation(
            title,
            f"{code(name)} gets its value on line {later[0]}, but this line runs before that. "
            f"Move the line that creates {code(name)} above this one.",
        )

    if name not in defined and _used_as_value(line, name):
        close = difflib.get_close_matches(name, list(defined), n=1, cutoff=0.8)
        if close:
            return Explanation(
                title,
                f"It looks like a typo for {code(close[0])}. Names have to be spelled exactly the same everywhere.",
                fix=fixes.replace_word(line, name, close[0], column),
            )
        return Explanation(
            title,
            f"If you meant the word itself, put it in quotes to make it text: {code(chr(34) + name + chr(34))}. "
            f"If it's meant to be a variable, give it a value first, like {code(name + ' = ...')}.",
            fix=fixes.replace_word(line, name, f'"{name}"', column),
        )

    return Explanation(
        title,
        f"There's no variable or function called {code(name)} at this point. Check the spelling, and make "
        f"sure it gets a value (for example {code(name + ' = 0')}) on a line that runs before this one.",
    )


def _used_as_value(line: str, name: str) -> bool:
    """True when *name* sits inside brackets, as in ``print(hello)``."""
    return bool(re.search(rf"[(,]\s*{re.escape(name)}\s*[),]", line))


@rule("UnboundLocalError")
def used_before_value_in_function(info, context, location):
    match = re.search(r"local variable '(\w+)'", info.message)
    if not match:
        return None
    name = match.group(1)
    function = location.name if location and location.name not in ("", "<module>") else "this function"
    source = context.source(location.file) if location else context.script_source
    set_at_top = any(top for _number, top in assignments(source).get(name, []))
    title = f"{_quoted(name)} is used before it has a value in this function"
    if not set_at_top:
        return Explanation(
            title,
            f"{code(name)} is given a value further down in {code(function + '()')}, but this line runs first. "
            f"Give {code(name)} a starting value before this line.",
        )
    return Explanation(
        title,
        f"Because {code(function + '()')} changes {code(name)}, Python treats it as the function's own variable, "
        f"separate from the one outside. The cleanest fix is to pass {code(name)} in as a parameter and "
        f"{code('return')} the new value.",
        alternative=f"or add {code('global ' + name)}",
    )
