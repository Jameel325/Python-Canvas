"""ValueError: the value is the right kind but unusable here."""

from __future__ import annotations

import ast
import re

from python_canvas.errors.describe import code, count
from python_canvas.errors.explain import Explanation, rule


def _text_of(shown: str) -> str:
    """The actual text inside a quoted value from an error message."""
    try:
        value = ast.literal_eval(shown)
    except (ValueError, SyntaxError):
        return shown
    return value if isinstance(value, str) else shown


@rule("ValueError")
def not_a_whole_number(info, context, location):
    match = re.match(r"invalid literal for int\(\) with base \d+: (.*)$", info.message, re.DOTALL)
    if not match:
        return None
    shown = match.group(1)
    text = _text_of(shown)
    typed = f" If it came from {code('input()')}, check what was typed." if context.uses_input(location) else ""
    if not text.strip():
        return Explanation(
            "int() was given empty text",
            f"{code('int()')} turns text into a whole number, but the text was empty. That usually means Enter "
            "was pressed without typing anything first.",
        )
    if re.fullmatch(r"\s*[+-]?\d*\.\d+\s*", text):
        return Explanation(
            f"{shown} isn't a whole number",
            f"{code('int()')} only accepts whole numbers like {code(chr(34) + '42' + chr(34))}. "
            f"For numbers with a decimal point, use {code('float()')} instead.",
        )
    return Explanation(
        f"{shown} isn't a whole number",
        f"{code('int()')} can only turn text into a number when the text looks like one, such as "
        f"{code(chr(34) + '42' + chr(34))}.{typed}",
    )


@rule("ValueError")
def not_a_number(info, context, location):
    match = re.match(r"could not convert string to float: (.*)$", info.message, re.DOTALL)
    if not match:
        return None
    typed = f" If it came from {code('input()')}, check what was typed." if context.uses_input(location) else ""
    return Explanation(
        f"{match.group(1)} isn't a number",
        f"{code('float()')} can only turn text into a number when the text looks like one, such as "
        f"{code(chr(34) + '3.14' + chr(34))}.{typed}",
    )


@rule("ValueError")
def values_and_variables_differ(info, context, location):
    match = re.match(r"too many values to unpack \(expected (\d+)(?:, got (\d+))?\)", info.message)
    if match:
        expected, got = match.groups()
        values = count(int(got), "value") if got else "more values"
        return Explanation(
            "There are more values than variables",
            f"This line splits {values} into {count(int(expected), 'variable')}. "
            "Add a variable for each value, or check where the values come from.",
        )
    match = re.match(r"not enough values to unpack \(expected (\d+), got (\d+)\)", info.message)
    if match:
        expected, got = match.groups()
        return Explanation(
            "There are fewer values than variables",
            f"This line expects {expected} values but only got {got}. Make the number of variables on the left "
            "match the number of values on the right.",
        )
    return None


@rule("ValueError")
def impossible_maths(info, context, location):
    message = info.message
    if message != "math domain error" and not re.match(r"expected a (?:nonnegative|positive) input", message):
        return None
    return Explanation(
        "That maths isn't possible",
        f"For example, {code('math.sqrt()')} can't take a negative number, and {code('math.log()')} needs a "
        "number above 0. Check the value passed in on this line.",
    )


@rule("ValueError")
def item_not_in_list(info, context, location):
    if re.match(r"list\.remove\(x\): x not in list", info.message):
        return Explanation(
            "That item isn't in the list",
            f"{code('remove()')} only works for items the list contains. You can check first with "
            f"{code('if item in my_list:')}.",
        )
    if re.match(r".* is not in list$", info.message):
        return Explanation(
            "That item isn't in the list",
            f"{code('index()')} only finds items the list contains. "
            f"You can check first with {code('if item in my_list:')}.",
        )
    if info.message == "substring not found":
        return Explanation(
            "That text wasn't found",
            f"{code('.index()')} stops the program when the text isn't there. Use {code('.find()')}, which gives "
            f"-1 instead, or check with {code('in')} first.",
        )
    return None
