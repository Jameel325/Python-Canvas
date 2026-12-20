"""Describing values and types in plain words.

Explanations use backticks for code, like Markdown: "`tries` is the number 2".
The output card shows the parts in backticks as small code labels.
"""

from __future__ import annotations

_TYPE_WORDS = {
    "int": "a whole number",
    "float": "a decimal number",
    "complex": "a complex number",
    "bool": "True or False",
    "str": "text",
    "bytes": "bytes",
    "NoneType": "None",
    "list": "a list",
    "tuple": "a tuple",
    "dict": "a dictionary",
    "set": "a set",
    "frozenset": "a frozen set",
    "range": "a range",
    "function": "a function",
    "builtin_function_or_method": "a built-in function",
    "method": "a method",
    "module": "a module",
    "type": "a class",
}

_PLURAL_WORDS = {
    "int": "Whole numbers",
    "float": "Decimal numbers",
    "bool": "True and False",
    "str": "Text",
    "list": "Lists",
    "tuple": "Tuples",
    "dict": "Dictionaries",
    "set": "Sets",
    "NoneType": "None",
    "module": "Modules",
    "function": "Functions",
}


def code(text: object) -> str:
    """Mark *text* as code. Backticks inside it are swapped for quotes so the
    marking can't break."""
    return "`" + str(text).replace("`", "'") + "`"


def type_words(type_name: str) -> str:
    """``"int"`` becomes "a whole number", ``"Player"`` becomes "a Player object"."""
    if type_name in _TYPE_WORDS:
        return _TYPE_WORDS[type_name]
    return f"a {type_name} object"


def type_plural(type_name: str) -> str:
    """``"list"`` becomes "Lists", ``"Player"`` becomes "Player objects"."""
    return _PLURAL_WORDS.get(type_name, f"{type_name} objects")


def count(number: int, singular: str, plural: str | None = None) -> str:
    """``count(3, "item")`` gives "3 items"."""
    word = singular if number == 1 else (plural or singular + "s")
    return f"{number} {word}"


def describe(name: str, info: dict) -> str:
    """A sentence fragment such as "`tries` is the number 2"."""
    kind = str(info.get("type", ""))
    shown = info.get("repr")
    length = info.get("length")
    subject = code(name)
    if kind in ("int", "float") and shown is not None:
        return f"{subject} is the number {shown}"
    if kind == "bool" and shown is not None:
        return f"{subject} is {shown}"
    if kind == "str" and shown is not None:
        return f"{subject} is the text {code(shown)}"
    if kind == "NoneType":
        return f"{subject} is None"
    if kind in ("list", "tuple", "set") and isinstance(length, int):
        if length == 0:
            return f"{subject} is an empty {kind}"
        return f"{subject} is a {kind} with {count(length, 'item')}"
    if kind == "dict" and isinstance(length, int):
        if length == 0:
            return f"{subject} is an empty dictionary"
        return f"{subject} is a dictionary with {count(length, 'key')}"
    if kind == "module":
        return f"{subject} is a module"
    if info.get("callable"):
        return f"{subject} is a function"
    return f"{subject} is {type_words(kind)}"


def is_number(info: dict) -> bool:
    return info.get("type") in ("int", "float")
