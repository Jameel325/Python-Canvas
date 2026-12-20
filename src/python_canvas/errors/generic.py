"""General explanations for error types that no specific rule covers."""

from __future__ import annotations

from python_canvas.errors.explain import Explanation
from python_canvas.errors.model import ErrorInfo

_GENERIC: dict[str, tuple[str, str]] = {
    "SyntaxError": (
        "Python couldn't understand this line",
        "Something here doesn't follow Python's grammar, so the program couldn't start. Look closely around the "
        "marked spot: a missing bracket, quote, comma or colon is the usual cause, sometimes on the line just above.",
    ),
    "IndentationError": (
        "The spaces at the start of this line are off",
        "Python uses the spaces at the start of each line to see which lines belong together. Check that this "
        "line is indented the same as the lines it belongs with.",
    ),
    "NameError": (
        "Python doesn't know one of the names on this line",
        "A variable or function is used before it exists. Check the spelling, and that it gets a value above "
        "this line.",
    ),
    "TypeError": (
        "A value is the wrong kind for this",
        "Python expected a different kind of value here, for example a number instead of text. The message "
        "below names the kinds involved, which tells you what to change.",
    ),
    "ValueError": (
        "A value isn't right for this",
        "The value is the right kind, but Python can't use it here. The message below says what was wrong with it.",
    ),
    "IndexError": (
        "That position doesn't exist",
        "Positions in lists and text start at 0, so the last one is one less than the length. This line asks "
        "for a position past the end.",
    ),
    "KeyError": (
        "That key isn't in the dictionary",
        "Check the spelling of the key, or use .get(), which gives None instead of an error.",
    ),
    "AttributeError": (
        "This value doesn't have that",
        "The name after the dot isn't something this kind of value has. Check the spelling, and that the value "
        "is the kind you expected.",
    ),
    "ZeroDivisionError": (
        "You can't divide by zero",
        "Dividing by zero has no answer. Check the value before dividing.",
    ),
    "FileNotFoundError": (
        "Python can't find that file",
        "Check the file's name and that it sits in the same folder as your program.",
    ),
    "ModuleNotFoundError": (
        "Python can't find that module",
        "If it's a package from the internet, it has to be installed into this project first. If it's one of "
        "your files, check its name.",
    ),
    "ImportError": (
        "Something couldn't be imported",
        "Check the spelling of the names on this line, including capital letters.",
    ),
    "UnboundLocalError": (
        "A variable is used before it has a value",
        "This function changes the variable, so Python treats it as the function's own. Give it a value inside "
        "the function first, or pass it in as a parameter.",
    ),
    "RecursionError": (
        "A function keeps calling itself without stopping",
        "A function that calls itself needs a check that ends the calls at some point.",
    ),
    "OverflowError": (
        "This number got too big",
        "The result is too large to work with here, which often means a loop keeps multiplying without stopping.",
    ),
    "MemoryError": (
        "The program ran out of memory",
        "It tried to keep more data than the computer has room for, often because a loop keeps adding to a "
        "list forever.",
    ),
    "StopIteration": (
        "There was nothing left to take",
        "next() was called after all the items were used up. A for loop takes care of this for you.",
    ),
    "NotImplementedError": (
        "This part isn't written yet",
        "The code says this feature still has to be written. Fill in the missing part of the function.",
    ),
    "AssertionError": ("An assert check failed", "assert stops the program when its condition is False."),
    "PermissionError": (
        "Python isn't allowed to do that",
        "Another program may be using the file, or it may be read-only.",
    ),
    "IsADirectoryError": ("That's a folder, not a file", "open() works with files, not folders."),
    "NotADirectoryError": (
        "Part of this path is a file, not a folder",
        "Check the path: one of the names that should be a folder is actually a file.",
    ),
    "FileExistsError": (
        "That file or folder already exists",
        "Pick another name, or check whether it exists first.",
    ),
    "TimeoutError": ("Something took too long", "An operation waited too long for an answer and gave up."),
    "ConnectionError": (
        "The connection didn't work",
        "The program couldn't talk to another computer or website. Check the internet connection and the address.",
    ),
    "EOFError": (
        "input() didn't get anything",
        "The input ended before anything was typed.",
    ),
    "UnicodeDecodeError": (
        "This file isn't plain UTF-8 text",
        'Open it with the encoding it was saved in, or in binary mode with "rb".',
    ),
    "UnicodeEncodeError": (
        "Some text couldn't be saved in this encoding",
        'Use UTF-8, which can store every language, for example open(name, "w", encoding="utf-8").',
    ),
    "OSError": (
        "The computer couldn't do that",
        "The operating system refused the request. The message below says why.",
    ),
    "RuntimeError": (
        "Something went wrong while the program was running",
        "The message below describes the problem.",
    ),
}

_FAMILIES = {
    "ConnectionRefusedError": "ConnectionError",
    "ConnectionResetError": "ConnectionError",
    "ConnectionAbortedError": "ConnectionError",
    "BrokenPipeError": "ConnectionError",
    "TabError": "IndentationError",
    "LookupError": "KeyError",
}


def explanation_for(info: ErrorInfo) -> Explanation:
    """A general explanation for *info*'s type, or for errors Python doesn't define."""
    name = _FAMILIES.get(info.type_name, info.type_name)
    if name in _GENERIC:
        title, body = _GENERIC[name]
        return Explanation(title, body)
    return Explanation(
        f"Your program stopped with {info.type_name}",
        "This kind of error comes from your own code or from a package rather than from Python itself. The "
        "message below explains what went wrong, and the marked line shows where it happened.",
    )
