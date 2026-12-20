"""IndexError, KeyError and AttributeError: looking for something that isn't there."""

from __future__ import annotations

import builtins
import difflib
import re

from python_canvas.errors import fixes
from python_canvas.errors.describe import code, count, describe, type_plural, type_words
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import failing_part, line_of, values_of_type

_CONTAINERS = {
    "list": ("list", "list", "item"),
    "string": ("str", "text", "character"),
    "tuple": ("tuple", "tuple", "item"),
}


@rule("IndexError")
def position_out_of_range(info, context, location):
    match = re.match(r"(list|string|tuple) index out of range", info.message)
    if not match:
        return None
    type_name, noun, item = _CONTAINERS[match.group(1)]
    part = failing_part(context, location)
    found = values_of_type(info, type_name)
    # Prefer the collection named just before the [ ] on the failing line.
    before_bracket = re.search(r"([A-Za-z_]\w*)\s*\[", part)
    if before_bracket and before_bracket.group(1) in info.values:
        name = before_bracket.group(1)
        found = [(name, info.values[name])] + [entry for entry in found if entry[0] != name]
    title = f"That position isn't in the {noun}"
    if not found or not isinstance(found[0][1].get("length"), int):
        return Explanation(
            title,
            f"Positions start at 0, so in a {noun} of 3 {item}s the last one is at position 2. "
            "This line asks for a position past the end.",
        )
    name, value = found[0]
    length = value["length"]
    if length == 0:
        return Explanation(
            title,
            f"{code(name)} is empty, so there's nothing at any position. Check that it has {item}s first, "
            f"for example with {code('if ' + name + ':')}.",
        )
    index = None
    inside = re.search(r"\[\s*(-?\d+|[A-Za-z_]\w*)\s*\]", part)
    if inside:
        token = inside.group(1)
        if re.fullmatch(r"-?\d+", token):
            index = token
        elif info.values.get(token, {}).get("type") == "int":
            index = info.values[token].get("repr")
    which = f", so position {index} doesn't exist" if index is not None else ""
    return Explanation(
        title,
        f"{code(name)} has {count(length, item)}, at positions 0 to {length - 1}{which}. Positions start at 0, "
        f"so the last one is {code(f'{name}[{length - 1}]')} (or {code(name + '[-1]')}).",
    )


@rule("IndexError")
def take_from_empty_list(info, context, location):
    if not info.message.startswith("pop from empty"):
        return None
    return Explanation(
        "The list is empty",
        f"{code('pop()')} takes an item off the list, but there's nothing left to take. Check that the list has "
        f"items first, for example with {code('if my_list:')}.",
    )


@rule("KeyError")
def missing_key(info, context, location):
    key = info.message.strip()
    if not key:
        return None
    part = failing_part(context, location)
    lookup = re.search(r"([A-Za-z_]\w*)\s*\[", part)
    name = lookup.group(1) if lookup else None
    keys = None
    if name and info.values.get(name, {}).get("type") == "dict":
        keys = info.values[name].get("keys")
    elif not name:
        dictionaries = values_of_type(info, "dict")
        if dictionaries:
            name, keys = dictionaries[0][0], dictionaries[0][1].get("keys")
    owner = code(name) if name else "The dictionary"
    sentences = ["Looking up a key that isn't in a dictionary stops the program."]
    fix = None
    if keys is not None:
        close = _closest_key(key, keys)
        if close:
            sentences = [f"Did you mean {code(close)}? Keys have to match exactly, including capital letters."]
            fix = _replace_key(line_of(context, location), key, close)
        elif keys:
            listed = ", ".join(code(k) for k in keys[:6])
            sentences.append(f"{owner} has these keys: {listed}.")
        else:
            sentences.append(f"{owner} has no keys at all yet.")
    if fix is None:
        getter = f"{name}.get({key})" if name else f"dictionary.get({key})"
        sentences.append(f"Check the spelling, or use {code(getter)}, which gives None instead of an error.")
    return Explanation(f"The dictionary has no key {key}", " ".join(sentences), fix=fix)


def _unquoted(key: str) -> str:
    return key[1:-1] if len(key) >= 2 and key[0] == key[-1] and key[0] in "'\"" else key


def _closest_key(key: str, keys: list[str]) -> str | None:
    wanted = _unquoted(key)
    plain = {_unquoted(k): k for k in keys}
    same_letters = [k for p, k in plain.items() if p.lower() == wanted.lower()]
    if same_letters:
        return same_letters[0]
    close = difflib.get_close_matches(wanted, list(plain), n=1, cutoff=0.8)
    return plain[close[0]] if close else None


def _replace_key(line: str, key: str, replacement: str) -> str | None:
    old, new = _unquoted(key), _unquoted(replacement)
    match = re.search(r"\[\s*(['\"])" + re.escape(old) + r"\1\s*\]", line)
    if not match:
        return None
    quote = match.group(1)
    start = match.start() + match.group(0).index(quote) + 1
    return fixes.checked(line[:start] + new + line[start + len(old) :])


@rule("AttributeError")
def attribute_of_none(info, context, location):
    match = re.match(r"'NoneType' object has no attribute '(\w+)'", info.message)
    if not match:
        return None
    attribute = match.group(1)
    found = values_of_type(info, "NoneType")
    start = describe(found[0][0], found[0][1]) if found else "This value is None"
    body = f"{start}, so it has no {code(attribute)}."
    source = context.source(location.file) if location else context.script_source
    in_place = re.search(
        r"^\s*(\w+)\s*=\s*\1\.(sort|append|reverse|extend|insert|remove|clear)\(", source, re.MULTILINE
    )
    if in_place:
        number = source[: in_place.start(1)].count("\n") + 1
        method = in_place.group(2)
        body += (
            f" Line {number} stores the result of {code('.' + method + '()')}, which changes the list in place "
            f"and gives back None, so call {code(in_place.group(1) + '.' + method + '(...)')} on its own line instead."
        )
    else:
        body += f" A value is often None when it comes from a function that doesn't {code('return')} anything."
    return Explanation("This value is None", body)


@rule("AttributeError")
def module_has_no_such_name(info, context, location):
    match = re.match(r"module '([\w.]+)' has no attribute '(\w+)'(.*)$", info.message, re.DOTALL)
    if not match or "consider renaming" in match.group(3) or "circular import" in match.group(3):
        return None
    module, attribute, rest = match.groups()
    suggestion = re.search(r"Did you mean:? '\.?(\w+)'", rest)
    title = f"The {module} module has no {attribute}"
    if suggestion:
        return Explanation(
            title,
            f"It looks like a typo for {code(suggestion.group(1))}. Names have to be spelled exactly the same, "
            "including capital letters.",
            fix=fixes.replace_word(line_of(context, location), attribute, suggestion.group(1)),
        )
    return Explanation(
        title,
        f"Check the spelling, or look up what {code(module)} offers: {code('print(dir(' + module + '))')} lists "
        "everything it contains.",
    )


@rule("AttributeError")
def value_has_no_such_attribute(info, context, location):
    match = re.match(r"'(\w+)' object has no attribute '(\w+)'(.*)$", info.message, re.DOTALL)
    if not match:
        return None
    kind, attribute, rest = match.groups()
    suggestion = re.search(r"Did you mean:? '\.?(\w+)'", rest)
    verb = "doesn't" if kind in ("str", "NoneType") else "don't"
    title = f"{type_plural(kind)} {verb} have {attribute}"
    line = line_of(context, location)
    if kind == "list" and attribute in ("push", "add"):
        return Explanation(
            "Lists use append() to add an item",
            f"To add an item to the end of a list, use {code('append()')}, as in {code('items.append(4)')}.",
            fix=fixes.replace_word(line, attribute, "append"),
        )
    if kind == "str" and attribute == "append":
        return Explanation(
            "Text can't be added to with append()",
            f"Text can't be changed in place. Make new text instead, by joining with {code('+')} or using an "
            "f-string, and store it back in the variable.",
        )
    if suggestion:
        return Explanation(
            title,
            f"It looks like a typo for {code(suggestion.group(1))}.",
            fix=fixes.replace_word(line, attribute, suggestion.group(1)),
        )
    if kind not in dir(builtins) and kind[:1].isupper():
        return Explanation(
            title,
            f"{code(kind)} objects get their attributes from lines like {code('self.' + attribute + ' = ...')}, "
            f"usually in {code('__init__')}. Check the spelling, and that the attribute is set before this line runs.",
        )
    return Explanation(
        title,
        f"Each kind of value has its own methods and attributes, and {type_words(kind)} has nothing called "
        f"{code(attribute)}. Check the spelling, and that the value is the kind you expected.",
    )
