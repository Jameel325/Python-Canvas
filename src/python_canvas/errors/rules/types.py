"""TypeError: a value is the wrong kind for what the code does with it."""

from __future__ import annotations

import builtins
import re

from python_canvas.errors import fixes
from python_canvas.errors.describe import code, count, describe, type_words
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import line_of, values_of_type

_NUMBERS = ("int", "float")
_REPLACE_EXAMPLE = 'word.replace("a", "b")'
_SLICE_EXAMPLE = '"z" + word[1:]'
#: Better names to suggest when a variable hides a built-in function.
_RENAMES = {
    "print": "message", "input": "answer", "str": "text", "list": "items", "sum": "total",
    "max": "biggest", "min": "smallest", "len": "length", "type": "kind", "dict": "data",
    "id": "item_id", "int": "number", "range": "numbers", "open": "opened", "round": "rounded",
}  # fmt: skip


@rule("TypeError")
def join_text_with_other(info, context, location):
    match = re.match(r'can only concatenate str \(not "(\w+)"\) to str', info.message)
    if not match:
        return None
    other = match.group(1)
    is_number = other in _NUMBERS
    numeric_text = [
        (name, value)
        for name, value in values_of_type(info, "str")
        if re.fullmatch(r"'\s*[+-]?\d+(\.\d+)?\s*'", str(value.get("repr", "")))
    ]
    if is_number and numeric_text and not values_of_type(info, other):
        name, value = numeric_text[0]
        body = (
            f"{describe(name, value)}, so {code('+')} tries to join text instead of adding numbers. "
            f"Turn it into a number first, for example {code('int(' + name + ')')}."
        )
        if context.uses_input(location):
            body += f" Anything typed into {code('input()')} arrives as text."
        return Explanation("You can't add a number to text", body)
    title = (
        "You can't join text and a number with +"
        if is_number
        else f"You can't join text and {type_words(other)} with +"
    )
    found = values_of_type(info, other)
    if found:
        name, value = found[0]
        if is_number:
            body = (
                f"{describe(name, value)}, but the parts around it are text. "
                "Python won't glue text and numbers together."
            )
        else:
            body = f"{describe(name, value)}, but the other parts are text. Python can only join text to text."
    else:
        body = f"One part is {type_words(other)}, but the parts around it are text. Python can only join text to text."
    explanation = Explanation(title, body)
    rewritten = fixes.concat_to_fstring(line_of(context, location), location.column if location else None)
    if rewritten is not None:
        explanation.fix, others = rewritten
        if others:
            explanation.alternative = f"or use {code('str(' + others[0] + ')')}"
    return explanation


@rule("TypeError")
def join_lists(info, context, location):
    match = re.match(r'can only concatenate (list|tuple) \(not "(\w+)"\) to \1', info.message)
    if not match:
        return None
    kind = match.group(1)
    if kind == "list":
        return Explanation(
            "You can only add a list to another list",
            f"{code('+')} joins two lists together. To add one item to the end of a list, "
            f"use {code('items.append(item)')} instead.",
        )
    return Explanation(
        "You can only add a tuple to another tuple",
        f"{code('+')} joins two tuples together. To add one item, add a tuple holding just that item, "
        f"like {code('numbers + (4,)')}.",
    )


@rule("TypeError")
def maths_with_wrong_types(info, context, location):
    match = re.match(r"unsupported operand type\(s\) for (.+?): '(\w+)' and '(\w+)'", info.message)
    if not match:
        return None
    operator, left, right = match.groups()
    if "NoneType" in (left, right):
        found = values_of_type(info, "NoneType")
        start = describe(found[0][0], found[0][1]) if found else "One of the values is None"
        return Explanation(
            "One of these values is None",
            f"{start}, so it can't be used with {code(operator)}. A value is often None when it comes "
            f"from a function that doesn't {code('return')} anything.",
        )
    if "str" in (left, right) and ({left, right} & set(_NUMBERS)):
        found = values_of_type(info, "str")
        start = describe(found[0][0], found[0][1]) if found else "One of the values is text"
        body = (
            f"{start}, so Python can't do maths with it. "
            f"Turn text into a number first with {code('int()')} or {code('float()')}."
        )
        if context.uses_input(location):
            body += f" Anything typed into {code('input()')} arrives as text, even when it looks like a number."
        return Explanation(f"You can't use {operator} with text and a number", body)
    return Explanation(
        f"You can't use {operator} with {type_words(left)} and {type_words(right)}",
        f"These two kinds of value can't be combined with {code(operator)}. "
        f"Check what each one holds, for example by printing it just before this line.",
    )


@rule("TypeError")
def compare_different_types(info, context, location):
    match = re.match(r"'(.+?)' not supported between instances of '(\w+)' and '(\w+)'", info.message)
    if not match:
        return None
    operator, left, right = match.groups()
    kinds = {left, right}
    if "str" in kinds and kinds & set(_NUMBERS):
        found = values_of_type(info, "str")
        start = describe(found[0][0], found[0][1]) if found else "One of the values is text"
        if context.uses_input(location):
            advice = (
                f"If it came from {code('input()')}, turn it into a number as it arrives: {code('int(input(...))')}."
            )
        else:
            advice = f"Turn the text into a number with {code('int()')} first."
        return Explanation(
            "You can't compare text with a number",
            f"{start}, and Python can't tell whether text is bigger or smaller than a number. {advice}",
        )
    if "NoneType" in kinds:
        return Explanation(
            "One of these values is None",
            f"Python can't compare None with {code(operator)}. A value is often None when it comes from a "
            f"function that doesn't {code('return')} anything.",
        )
    return Explanation(
        f"You can't compare {type_words(left)} and {type_words(right)} with {operator}",
        f"{code(operator)} only works between values that can be put in order, such as two numbers or two "
        "pieces of text. Check what each side holds.",
    )


@rule("TypeError")
def wrong_number_of_values(info, context, location):
    message = info.message
    match = re.match(
        r"(?:(\w+)\.)?(\w+)\(\) takes (?:from )?(\d+)(?: to (\d+))? positional arguments? but (\d+) (?:was|were) given",
        message,
    )
    if match:
        owner, function, low, high, given = match.groups()
        expected = int(high or low)
        if owner and int(given) == expected + 1:
            return Explanation(
                "A method is missing self",
                f"When you call a method on an object, Python passes the object in as the first value. "
                f"Add {code('self')} as the first name in the brackets of {code('def ' + function + '(...)')}.",
            )
        takes = count(expected, "value") if not high else f"{low} to {high} values"
        return Explanation(
            f"{function}() was given too many values",
            f"{code(function + '()')} takes {takes}, but this line gives it {given}. "
            f"Compare the values in the brackets with the {code('def ' + function + '(...)')} line.",
        )
    match = re.match(
        r"(?:(\w+)\.)?(\w+)\(\) missing (\d+) required (?:positional |keyword-only )?arguments?: (.+)", message
    )
    if match:
        function, missing = match.group(2), re.findall(r"'(\w+)'", match.group(4))
        names = " and ".join(code(name) for name in missing)
        it = "it" if len(missing) == 1 else "them"
        quoted = " and ".join(f"\u201c{name}\u201d" for name in missing)
        return Explanation(
            f"{function}() needs a value for {quoted}",
            f"The {code('def ' + function + '(...)')} line asks for {names}, but this call doesn't give {it}. "
            f"Add {it} inside the brackets, in the same order as the {code('def')} line.",
        )
    match = re.match(r"(?:(\w+)\.)?(\w+)\(\) got an unexpected keyword argument '(\w+)'", message)
    if match:
        function, name = match.group(2), match.group(3)
        return Explanation(
            f"{function}() has no setting called \u201c{name}\u201d",
            f"This line passes {code(name + '=...')}, but {code(function + '()')} has no parameter with that name. "
            f"Check the spelling against the function's {code('def')} line.",
        )
    return None


@rule("TypeError")
def not_a_function(info, context, location):
    match = re.match(r"'(\w+)' object is not callable", info.message)
    if not match:
        return None
    kind = match.group(1)
    found = values_of_type(info, kind)
    if found:
        name, value = found[0]
        if name in dir(builtins):
            better = _RENAMES.get(name, f"my_{name}")
            return Explanation(
                f"{name} isn't a function any more",
                f"Your code stores {type_words(kind)} in a variable called {code(name)}, which hides Python's own "
                f"{code(name + '()')}. Rename that variable (for example to {code(better)}) everywhere it's used.",
            )
        extra = f" If you meant to multiply, use {code('*')}." if kind in _NUMBERS else ""
        return Explanation(
            f"You're using {type_words(kind)} as if it were a function",
            f"Brackets straight after a name, like {code(name + '(...)')}, mean \u201crun this function\u201d. "
            f"{describe(name, value)}, not a function.{extra}",
        )
    extra = f" If you meant to multiply, use {code('*')}, as in {code('2 * (3 + 4)')}." if kind in _NUMBERS else ""
    return Explanation(
        f"You're using {type_words(kind)} as if it were a function",
        f"Brackets straight after a value mean \u201crun this function\u201d, but this value is "
        f"{type_words(kind)}.{extra}",
    )


@rule("TypeError")
def square_brackets_on_wrong_type(info, context, location):
    match = re.match(r"'(\w+)' object is not subscriptable", info.message)
    if not match:
        return None
    kind = match.group(1)
    found = values_of_type(info, kind)
    start = describe(found[0][0], found[0][1]) if found else f"This value is {type_words(kind)}"
    if kind == "NoneType":
        return Explanation(
            "This value is None, so [ ] can't be used on it",
            f"{start}. A value is often None when it comes from a function without a {code('return')}, or from "
            f"methods like {code('sort()')} that change a list in place and give back None.",
        )
    if kind in _NUMBERS:
        return Explanation(
            "Numbers can't be used with [ ]",
            "Square brackets pick an item out of a list, text or dictionary. "
            f"{start}, so there's nothing to pick from.",
        )
    if kind in ("function", "builtin_function_or_method", "method", "type"):
        name = found[0][0] if found else "name"
        return Explanation(
            "Use round brackets to call a function",
            f"Square brackets pick items out of collections, but {code(name)} is a function. "
            f"To call it, use round brackets: {code(name + '(...)')}.",
        )
    return None


@rule("TypeError")
def loop_over_wrong_type(info, context, location):
    match = re.match(r"'(\w+)' object is not iterable", info.message)
    if not match:
        return None
    kind = match.group(1)
    if kind in _NUMBERS:
        return Explanation(
            "You can't loop over a number",
            f"A {code('for')} loop needs a collection to go through, such as a list or a piece of text. "
            f"To repeat something a number of times, loop over {code('range(...)')} instead.",
            fix=fixes.range_loop(line_of(context, location)),
        )
    if kind == "NoneType":
        return Explanation(
            "You can't loop over None",
            f"This value is None, so there's nothing to go through. It often comes from a function that "
            f"doesn't {code('return')} anything.",
        )
    return None


@rule("TypeError")
def no_length(info, context, location):
    match = re.match(r"object of type '(\w+)' has no len\(\)", info.message)
    if not match:
        return None
    kind = match.group(1)
    if kind in _NUMBERS:
        return Explanation(
            "Numbers don't have a length",
            f"{code('len()')} counts the items in a list, the characters in text or the keys in a dictionary. "
            f"To count the digits of a number, turn it into text first: {code('len(str(number))')}.",
        )
    return Explanation(
        f"{type_words(kind).capitalize()} doesn't have a length",
        f"{code('len()')} counts the items in a list, the characters in text or the keys in a dictionary.",
    )


@rule("TypeError")
def positions_must_be_numbers(info, context, location):
    match = re.match(r"(string|list|tuple) indices must be integers(?: or slices)?, not '?(\w+)'?", info.message)
    if not match:
        return None
    kind, given = match.groups()
    where = "text" if kind == "string" else f"a {kind}"
    body = f"Square brackets after {where} pick an item by its position, like {code('[0]')} for the first one. "
    if given == "float":
        body += (
            f"Turn a decimal into a whole number with {code('int()')}, "
            f"or divide with {code('//')} instead of {code('/')}."
        )
    elif given == "str" and context.uses_input(location):
        body += f"If the position came from {code('input()')}, turn it into a number with {code('int()')} first."
    else:
        body += "To look things up by name instead, use a dictionary."
    return Explanation(f"Positions in {where} must be whole numbers", body)


@rule("TypeError")
def cannot_change_in_place(info, context, location):
    match = re.match(r"'(\w+)' object does not support item assignment", info.message)
    if not match:
        return None
    kind = match.group(1)
    if kind == "str":
        return Explanation(
            "Text can't be changed one letter at a time",
            f"Once text is created, its letters can't be replaced. Build new text instead, for example with "
            f"{code(_REPLACE_EXAMPLE)} or {code(_SLICE_EXAMPLE)}.",
        )
    if kind == "tuple":
        return Explanation(
            "Tuples can't be changed",
            "Once a tuple is created, its items can't be replaced. Use a list (with square brackets) "
            "if the items need to change.",
        )
    return None


@rule("TypeError")
def unhashable(info, context, location):
    match = re.search(r"unhashable type: '(\w+)'", info.message)
    if not match:
        return None
    kind = match.group(1)
    return Explanation(
        f"{type_words(kind).capitalize()} can't be used as a dictionary key",
        "Dictionary keys and set items must be values that can't change, such as numbers, text or tuples. "
        f"Use a tuple, like {code('(1, 2)')}, instead of a list.",
    )
