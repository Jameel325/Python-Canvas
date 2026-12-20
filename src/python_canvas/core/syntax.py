"""A small, forgiving Python tokenizer for syntax colouring.

Python's own ``tokenize`` module needs complete, valid code, but an editor has
to colour code while it is being typed, one line at a time. This tokenizer
works on a single line and carries a small *state* number from line to line,
so text inside triple-quoted strings is still coloured correctly.

Each token is a tuple ``(start, length, kind)`` where *kind* is one of the
constants below.
"""

from __future__ import annotations

import builtins
import keyword
import re

COMMENT = "comment"
KEYWORD = "keyword"
BUILTIN = "builtin"
STRING = "string"
BRACE = "brace"  # the { } inside f-strings
NUMBER = "number"
OPERATOR = "operator"
NAME = "name"
DEFINITION = "definition"  # the name after def or class
DECORATOR = "decorator"
SELF = "self"

Token = tuple[int, int, str]

# Line states. A line that ends inside a triple-quoted string passes one of
# these on to the next line.
NORMAL = 0
_TRIPLE_STATES = {
    (False, "'''"): 1,
    (False, '"""'): 2,
    (True, "'''"): 3,
    (True, '"""'): 4,
}
_STATE_DETAILS = {state: details for details, state in _TRIPLE_STATES.items()}

KEYWORDS = frozenset(keyword.kwlist)
BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith("_") and name not in KEYWORDS)
_SOFT_KEYWORDS = frozenset({"match", "case"})
_BLOCK_ENDERS = frozenset({"return", "pass", "break", "continue", "raise"})

_STRING_START = re.compile(r"(?i)(rb|br|fr|rf|tr|rt|b|r|u|f|t)?('''|\"\"\"|'|\")")
_IDENTIFIER = re.compile(r"[^\W\d]\w*")
_NUMBER = re.compile(
    r"(0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+"
    r"|(\d[\d_]*\.?[\d_]*|\.\d[\d_]*)([eE][+-]?\d[\d_]*)?[jJ]?)"
)
_DECORATOR = re.compile(r"@[^\W\d][\w.]*")
_OPERATORS = frozenset("+-*/%=<>!&|^~@.,:;()[]{}")


def tokenize(line: str, state: int = NORMAL) -> tuple[list[Token], int]:
    """Split one line of Python into coloured tokens.

    Returns the tokens and the state to pass to the next line.
    """
    tokens: list[Token] = []
    length = len(line)
    position = 0

    if state in _STATE_DETAILS:
        is_f, quote = _STATE_DETAILS[state]
        end = _find_string_end(line, 0, quote)
        if end == -1:
            _add_string(tokens, line, 0, length, is_f, 0)
            return tokens, state
        _add_string(tokens, line, 0, end, is_f, 0)
        position = end
        state = NORMAL

    first_word_seen = False
    expect_definition = False
    while position < length:
        char = line[position]
        if char in " \t\f":
            position += 1
            continue
        if char == "#":
            tokens.append((position, length - position, COMMENT))
            break

        match = _STRING_START.match(line, position)
        if match:
            prefix, quote = match.group(1) or "", match.group(2)
            is_f = "f" in prefix.lower() or "t" in prefix.lower()
            body_start = match.end()
            end = _find_string_end(line, body_start, quote)
            if end == -1:
                if len(quote) == 3:
                    _add_string(tokens, line, position, length, is_f, len(prefix) + 3)
                    return tokens, _TRIPLE_STATES[(is_f, quote)]
                end = length  # an unfinished one-line string runs to the end
            _add_string(tokens, line, position, end, is_f, len(prefix) + len(quote))
            position = end
            first_word_seen = True
            continue

        if char.isdigit() or (char == "." and position + 1 < length and line[position + 1].isdigit()):
            match = _NUMBER.match(line, position)
            if match and match.end() > position:
                tokens.append((position, match.end() - position, NUMBER))
                position = match.end()
                first_word_seen = True
                continue

        if char == "@" and not first_word_seen:
            match = _DECORATOR.match(line, position)
            if match:
                tokens.append((position, match.end() - position, DECORATOR))
                position = match.end()
                first_word_seen = True
                continue

        match = _IDENTIFIER.match(line, position)
        if match:
            word = match.group()
            kind = NAME
            if expect_definition:
                kind = DEFINITION
                expect_definition = False
            elif word in KEYWORDS:
                kind = KEYWORD
                expect_definition = word in ("def", "class")
            elif word in _SOFT_KEYWORDS and not first_word_seen and line.rstrip().endswith(":"):
                kind = KEYWORD
            elif word in ("self", "cls"):
                kind = SELF
            elif word in BUILTINS and not _is_attribute(line, position):
                kind = BUILTIN
            tokens.append((position, len(word), kind))
            position = match.end()
            first_word_seen = True
            continue

        if char in _OPERATORS:
            tokens.append((position, 1, OPERATOR))
        position += 1
        first_word_seen = True
    return tokens, state


def _is_attribute(line: str, position: int) -> bool:
    """True when the word at *position* follows a dot, like ``.count``."""
    index = position - 1
    while index >= 0 and line[index] in " \t":
        index -= 1
    return index >= 0 and line[index] == "."


def _find_string_end(line: str, start: int, quote: str) -> int:
    """Index just past the closing *quote*, or -1 if the string continues."""
    index = start
    while index < len(line):
        if line[index] == "\\":
            index += 2
            continue
        if line.startswith(quote, index):
            return index + len(quote)
        index += 1
    return -1


def _add_string(tokens: list[Token], line: str, start: int, end: int, is_f: bool, body_offset: int) -> None:
    """Add a string token, marking the ``{ }`` of f-strings separately."""
    if not is_f:
        tokens.append((start, end - start, STRING))
        return
    segment_start = start
    index = start + body_offset
    while index < end:
        char = line[index]
        if char in "{}" and index + 1 < end and line[index + 1] == char:
            index += 2  # doubled braces are literal text
            continue
        if char == "{":
            if index > segment_start:
                tokens.append((segment_start, index - segment_start, STRING))
            close = _matching_brace(line, index, end)
            tokens.append((index, 1, BRACE))
            if close > index + 1:
                tokens.append((index + 1, close - index - 1, NAME))
            if close < end:
                tokens.append((close, 1, BRACE))
                index = close + 1
            else:
                index = end
            segment_start = index
            continue
        index += 1
    if end > segment_start:
        tokens.append((segment_start, end - segment_start, STRING))


def _matching_brace(line: str, open_index: int, end: int) -> int:
    depth = 0
    for index in range(open_index, end):
        if line[index] == "{":
            depth += 1
        elif line[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    return end


# ---------------------------------------------------------------------------
# Helpers used by the editor's automatic indentation
# ---------------------------------------------------------------------------


def code_part(line: str, state: int = NORMAL) -> str:
    """The line without its trailing comment."""
    tokens, _ = tokenize(line, state)
    for start, _length, kind in tokens:
        if kind == COMMENT:
            return line[:start]
    return line


def open_bracket_balance(line: str, state: int = NORMAL) -> int:
    """How many more brackets this line opens than it closes."""
    tokens, _ = tokenize(line, state)
    balance = 0
    for start, _length, kind in tokens:
        if kind == OPERATOR:
            char = line[start]
            if char in "([{":
                balance += 1
            elif char in ")]}":
                balance -= 1
    return balance


def ends_block(line: str) -> bool:
    """True for lines like ``return x`` or ``break`` after which the next line
    usually moves one level to the left."""
    stripped = line.strip()
    first = re.split(r"[\s(;]", stripped, maxsplit=1)[0] if stripped else ""
    return first in _BLOCK_ENDERS
