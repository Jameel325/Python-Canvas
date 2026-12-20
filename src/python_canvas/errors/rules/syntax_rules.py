"""Syntax errors: Python couldn't read the code, so nothing ran at all."""

from __future__ import annotations

import keyword
import re

from python_canvas.core import syntax
from python_canvas.errors import fixes
from python_canvas.errors.describe import code
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import first_word, line_of

_CLOSERS = {"(": ")", "[": "]", "{": "}"}
_PRINT_EXAMPLE = 'print("Hello")'
_OPENERS = {closer: opener for opener, closer in _CLOSERS.items()}
_CURLY_QUOTES = "\u201c\u201d\u201e\u201f\u2018\u2019\u201a\u201b\u2032\u2033"
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_ODD_SPACES = "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u200b\u202f\u205f\u3000\ufeff"


@rule("SyntaxError")
def missing_colon(info, context, location):
    if not info.message.startswith("expected ':'"):
        return None
    line = line_of(context, location)
    return Explanation(
        "A colon is missing at the end of this line",
        f"Lines that start a block, like {code('if')}, {code('for')}, {code('while')} and {code('def')}, "
        f"end with a colon {code(':')}. The indented lines below then belong to that block.",
        fix=fixes.add_colon(line),
    )


@rule("SyntaxError")
def bracket_never_closed(info, context, location):
    match = re.match(r"'([(\[{])' was never closed", info.message)
    if not match:
        return None
    opener = match.group(1)
    line = line_of(context, location)
    where = f"on line {location.line} " if location else ""
    fix = None
    if location is not None:
        following = context.line(location.file, location.line + 1)
        indent = len(line) - len(line.lstrip())
        if not following.strip() or len(following) - len(following.lstrip()) <= indent:
            fix = fixes.close_brackets(line)
    return Explanation(
        "A bracket is opened but never closed",
        f"The {code(opener)} {where}needs a matching {code(_CLOSERS[opener])}. "
        "Every bracket you open has to be closed again with the same kind.",
        fix=fix,
    )


@rule("SyntaxError")
def extra_closing_bracket(info, context, location):
    match = re.match(r"unmatched '([)\]}])'", info.message)
    if not match:
        return None
    closer = match.group(1)
    line = line_of(context, location)
    fix = None
    if location is not None and location.column is not None and line[location.column : location.column + 1] == closer:
        fix = fixes.checked(line[: location.column] + line[location.column + 1 :])
    return Explanation(
        "There's an extra closing bracket",
        f"This {code(closer)} doesn't have a matching {code(_OPENERS[closer])} before it. "
        "Remove it, or add the opening bracket that's missing.",
        fix=fix,
    )


@rule("SyntaxError")
def brackets_do_not_match(info, context, location):
    match = re.match(r"closing parenthesis '(.)' does not match opening parenthesis '(.)'", info.message)
    if not match:
        return None
    closer, opener = match.groups()
    line = line_of(context, location)
    fix = None
    if location is not None and location.column is not None and line[location.column : location.column + 1] == closer:
        fix = fixes.checked(line[: location.column] + _CLOSERS.get(opener, closer) + line[location.column + 1 :])
    return Explanation(
        "These brackets don't match",
        f"A {code(opener)} is opened, but it's closed with {code(closer)}. "
        f"Brackets always close with their own kind: {code('( )')}, {code('[ ]')} or {code('{ }')}.",
        fix=fix,
    )


@rule("SyntaxError")
def text_missing_closing_quote(info, context, location):
    if not info.message.startswith("unterminated string literal"):
        return None
    line = line_of(context, location)
    start = location.column if location and location.column is not None else 0
    quote = next((ch for ch in line[start:] if ch in "'\""), '"')
    stripped = line.rstrip()
    opening = stripped.find(quote, start)
    rest = stripped[opening + 1 :] if opening >= 0 else ""
    closing = len(rest) - len(rest.rstrip(")"))
    fix = None
    if opening >= 0 and closing:
        fix = fixes.checked(stripped[: len(stripped) - closing] + quote + stripped[len(stripped) - closing :])
    if fix is None:
        fix = fixes.checked(stripped + quote)
    return Explanation(
        "A piece of text is missing its closing quote",
        f"Text starts and ends with the same quote mark. This line opens text with {code(quote)} "
        f"but never closes it, so add a matching {code(quote)} where the text should end.",
        fix=fix,
    )


@rule("SyntaxError")
def text_block_never_closed(info, context, location):
    if not info.message.startswith("unterminated triple-quoted string literal"):
        return None
    line = line_of(context, location)
    quotes = "'''" if "'''" in line and '"""' not in line else '"""'
    return Explanation(
        "A block of text is never closed",
        f"Text that starts with {code(quotes)} keeps going until the next {code(quotes)}. "
        "Add the three closing quotes where your text should end.",
    )


@rule("SyntaxError")
def missing_comma(info, context, location):
    if "Perhaps you forgot a comma?" not in info.message:
        return None
    return Explanation(
        "A comma might be missing",
        "Python found two values side by side with nothing between them. "
        f"Separate the items with commas, like {code('[1, 2, 3]')} or {code('print(name, score)')}.",
    )


@rule("SyntaxError")
def single_equals(info, context, location):
    message = info.message
    line = line_of(context, location)
    compares = first_word(line) in ("if", "elif", "while", "assert", "return")
    if "Maybe you meant '==' or ':=' instead of '='?" in message or (
        "Maybe you meant '==' instead of '='?" in message and compares
    ):
        return Explanation(
            "Use == to compare two values",
            f"A single {code('=')} stores a value in a variable. To check whether two things are equal, "
            f"as in {code('if x == 5:')}, use two equals signs.",
            fix=fixes.double_equals(line),
        )
    if message.startswith("cannot assign to"):
        swapped = None
        match = re.match(r"^\s*(.+?)\s*=\s*([A-Za-z_]\w*)\s*$", line)
        if match and message.startswith("cannot assign to literal"):
            swapped = fixes.checked(f"{match.group(2)} = {match.group(1)}")
        return Explanation(
            "The variable's name goes on the left of =",
            f"{code('=')} stores the value on its right in the variable named on its left, like {code('score = 0')}. "
            f"Swap the two sides, or use {code('==')} if you meant to compare them.",
            fix=swapped,
        )
    return None


@rule("SyntaxError")
def print_without_brackets(info, context, location):
    if not info.message.startswith("Missing parentheses in call to 'print'"):
        return None
    return Explanation(
        "print needs brackets",
        f"In Python 3, {code('print')} is a function, so whatever it shows goes inside brackets, "
        f"like {code(_PRINT_EXAMPLE)}.",
        fix=fixes.print_call(line_of(context, location)),
    )


@rule("SyntaxError")
def unusual_character(info, context, location):
    match = re.match(r"invalid (?:non-printable )?character (?:'(.)' )?\(?U\+([0-9A-Fa-f]+)\)?", info.message)
    if not match:
        return None
    character = chr(int(match.group(2), 16))
    line = line_of(context, location)
    if character in _CURLY_QUOTES:
        return Explanation(
            "This line has a curly quote",
            f"Quotes copied from documents or websites are often curly, like \u201c and \u201d. "
            f"Python only understands straight quotes: {code(chr(34))} and {code(chr(39))}.",
            fix=fixes.straighten_quotes(line),
        )
    if character in _DASHES:
        return Explanation(
            "This line has a dash instead of a minus sign",
            f"{code(character)} looks like a minus sign, but it's a different character, often copied from a "
            f"document. Delete it and type {code('-')} instead.",
            fix=fixes.checked(line.replace(character, "-")),
        )
    if character in _ODD_SPACES:
        return Explanation(
            "This line has an invisible character Python can't read",
            "Text copied from websites or documents sometimes contains special spaces that look normal. "
            "Delete the spaces around the marked spot and type them again.",
            fix=fixes.checked("".join(" " if ch in _ODD_SPACES else ch for ch in line)),
        )
    if character in "\u00d7\u00f7":
        return Explanation(
            "Use * to multiply and / to divide",
            f"Python doesn't understand {code(character)}. Multiply with {code('*')} and divide with {code('/')}.",
            fix=fixes.checked(line.replace("\u00d7", "*").replace("\u00f7", "/")),
        )
    return Explanation(
        "There's a character Python doesn't understand",
        f"The character {code(character)} can't be used in Python code here. It may have come from copied "
        "text, so delete it and type that part again by hand.",
    )


@rule("SyntaxError")
def name_starts_with_number(info, context, location):
    if info.message != "invalid decimal literal":
        return None
    line = line_of(context, location)
    start = location.column if location and location.column is not None else 0
    match = re.search(r"\d[\d_]*[A-Za-z_]\w*", line[max(start - 3, 0) :]) or re.search(r"\d[\d_]*[A-Za-z_]\w*", line)
    if not match:
        return None
    word = match.group()
    digits = re.match(r"\d[\d_]*", word).group()
    letters = word[len(digits) :]
    if len(letters) == 1:
        return Explanation(
            "Put * between a number and a name to multiply",
            f"Python reads {code(word)} as one broken number. "
            f"To multiply, write it as {code(digits + ' * ' + letters)}.",
            fix=fixes.replace_word(line, word, f"{digits} * {letters}"),
        )
    better = letters.lstrip("_") + digits
    return Explanation(
        "A name can't start with a number",
        f"Names can contain digits, but they can't begin with one, so Python can't read {code(word)}. "
        f"Rename it, for example to {code(better)}.",
        fix=fixes.replace_word(line, word, better),
    )


@rule("SyntaxError")
def outside_function_or_loop(info, context, location):
    match = re.match(r"'(return|yield)' outside function", info.message)
    if match:
        word = match.group(1)
        return Explanation(
            f"{word} only works inside a function",
            f"{code(word)} hands a value back from a function, so it has to be inside a {code('def')} block. "
            "Check that this line is indented under the function it belongs to.",
        )
    match = re.match(r"'(break|continue)' (?:outside loop|not properly in loop)", info.message)
    if match:
        word = match.group(1)
        return Explanation(
            f"{word} only works inside a loop",
            f"{code(word)} controls a {code('for')} or {code('while')} loop, so it has to be indented inside one.",
        )
    return None


@rule("SyntaxError")
def try_without_except(info, context, location):
    if not info.message.startswith("expected 'except' or 'finally' block"):
        return None
    return Explanation(
        "A try needs an except",
        f"After a {code('try:')} block, Python expects an {code('except')} block saying what to do if something "
        f"goes wrong. Add one that lines up with the {code('try')}.",
    )


@rule("SyntaxError")
def keyword_used_as_name(info, context, location):
    line = line_of(context, location)
    match = re.match(r"^\s*([A-Za-z_]\w*)\s*(?:=|\+=|-=)(?!=)", line)
    if not match or not keyword.iskeyword(match.group(1)) or match.group(1) in ("True", "False", "None"):
        return None
    word = match.group(1)
    better = f"{word}_name" if word == "class" else f"my_{word}"
    return Explanation(
        f"{word} is a word Python keeps for itself",
        f"Words like {code('class')}, {code('for')} and {code('if')} have special jobs in Python, so they can't "
        f"be used as variable names. Pick another name, such as {code(better)}.",
        fix=fixes.replace_word(line, word, better),
    )


@rule("SyntaxError")
def else_without_if(info, context, location):
    line = line_of(context, location)
    word = first_word(line)
    if word not in ("else", "elif") or not info.message.startswith("invalid syntax"):
        return None
    return Explanation(
        f"This {word} isn't connected to an if",
        f"{code('else')} and {code('elif')} must line up exactly with an {code('if')} above them, with nothing "
        "else in between at that level. Check the spaces at the start of this line and of the lines above.",
    )


@rule("SyntaxError")
def f_string_problem(info, context, location):
    if not info.message.startswith("f-string"):
        return None
    return Explanation(
        "Something is wrong inside this f-string",
        f"The parts of an f-string inside {code('{ }')} are Python code. Check that every {code('{')} has a "
        f"matching {code('}')} and that the code inside them is complete.",
    )


# ---------------------------------------------------------------------------
# Indentation
# ---------------------------------------------------------------------------

_BLOCK_NAMES = {"function definition": "def", "class definition": "class"}


@rule("IndentationError")
def block_needs_indent(info, context, location):
    match = re.match(r"expected an indented block after (.+?) on line (\d+)", info.message)
    if not match:
        return None
    described, header_number = match.group(1), int(match.group(2))
    word = _BLOCK_NAMES.get(described) or (re.search(r"'(\w+)'", described) or re.search(r"(\w+)", described)).group(1)
    explanation = Explanation(
        "This line needs to be indented",
        f"Lines that belong to the {code(word)} on line {header_number} must start with 4 more spaces than it, "
        f"so Python knows they're inside it. If the block should do nothing yet, write {code('pass')} there.",
    )
    if location is not None:
        header = context.line(location.file, header_number).strip()
        body = line_of(context, location).strip()
        if header and body:
            candidate = f"{header}\n    {body}"
            if fixes.is_valid(syntax.code_part(header).rstrip() + "\n    " + body):
                explanation.fix = candidate
                explanation.fix_checked = True
    return explanation


@rule("IndentationError")
def unexpected_indent(info, context, location):
    if not info.message.startswith("unexpected indent"):
        return None
    return Explanation(
        "This line is indented when it shouldn't be",
        "Spaces at the start of a line tell Python that the line belongs to the block above it. "
        "The line above doesn't start a block, so remove the extra spaces.",
    )


@rule("IndentationError")
def indent_does_not_line_up(info, context, location):
    if not info.message.startswith("unindent does not match any outer indentation level"):
        return None
    return Explanation(
        "This line doesn't line up with the lines above",
        "When a block ends, the next line has to start at exactly the same place as an earlier line. "
        "Check how many spaces this line starts with; sticking to multiples of 4 keeps everything lined up.",
    )


@rule("TabError")
def tabs_and_spaces(info, context, location):
    return Explanation(
        "Tabs and spaces are mixed up",
        "This line's indentation mixes tab characters with spaces, which Python doesn't allow. "
        "Delete the space at the start of the line and indent it again; in Python Canvas the Tab key "
        "always types spaces.",
    )
