"""Suggested fixes: a corrected version of the line that failed.

Every suggestion is checked with Python's own parser before it is shown, so
an explanation never suggests code that doesn't work. Suggestions are
returned without the line's indentation, ready to show in the output card.
"""

from __future__ import annotations

import ast
import re

from python_canvas.core import syntax

#: Ways to make a single line parse on its own: (prefix, suffix, column shift).
_WRAPPERS = (
    ("", "", 0),
    ("", "\n    pass", 0),
    ("if True:\n    pass\n", "\n    pass", 0),
    ("try:\n    pass\n", "\n    pass", 0),
    ("def _f():\n ", "", 1),
    ("while True:\n ", "", 1),
)


def parse_line(line: str) -> tuple[ast.Module, int, int] | None:
    """Parse one line of code (without indentation).

    Returns the tree, the line number the code ends up on, and how many
    characters it was shifted to the right, or ``None`` if it doesn't parse.
    """
    for prefix, suffix, shift in _WRAPPERS:
        try:
            tree = ast.parse(prefix + line + suffix)
        except (SyntaxError, ValueError):
            continue
        return tree, prefix.count("\n") + 1, shift
    return None


def is_valid(line: str) -> bool:
    return parse_line(line.strip()) is not None


def checked(line: str | None) -> str | None:
    """*line* without indentation, or ``None`` if it isn't valid Python."""
    if not line:
        return None
    stripped = line.strip()
    return stripped if is_valid(stripped) else None


def _char_offset(text: str, byte_offset: int) -> int:
    return len(text.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore"))


# ---------------------------------------------------------------------------
# Joining text with +
# ---------------------------------------------------------------------------


def concat_to_fstring(line: str, column: int | None = None) -> tuple[str, list[str]] | None:
    """Rewrite text joined with ``+`` as an f-string.

    ``print("You have " + tries + " tries left")`` becomes
    ``print(f"You have {tries} tries left")``. Also returns the code of the
    parts that weren't text (``["tries"]``), for the ``str(tries)`` hint.
    """
    stripped = line.strip()
    indent = len(line) - len(line.lstrip())
    parsed = parse_line(stripped)
    if parsed is None:
        return None
    tree, line_number, shift = parsed
    chains = [node for node in ast.walk(tree) if _is_add(node) and node.lineno == line_number]
    # Keep only the outermost "a + b + c" chains.
    inner = {id(child) for node in chains for child in (node.left, node.right) if _is_add(child)}
    chains = [node for node in chains if id(node) not in inner]
    if not chains:
        return None
    target = column - indent if column is not None else None

    def contains(node: ast.BinOp) -> bool:
        start = _char_offset(stripped, node.col_offset - shift)
        end = _char_offset(stripped, node.end_col_offset - shift)
        return target is None or start <= target < end

    chain = next((node for node in chains if contains(node)), chains[0])
    operands = _flatten(chain)
    if not any(_is_text(op) for op in operands) or all(_is_text(op) for op in operands):
        return None
    quote = '"' if not any('"' in op.value for op in operands if _is_text(op)) else "'"
    pieces, others = [], []
    for operand in operands:
        if _is_text(operand):
            value = operand.value
            if quote in value or "\\" in value or "\n" in value:
                return None
            pieces.append(value.replace("{", "{{").replace("}", "}}"))
        else:
            segment = _segment(stripped, operand, shift)
            if segment is None or any(ch in segment for ch in (quote, "\\", "{", "}")):
                return None
            pieces.append("{" + segment + "}")
            others.append(segment)
    start = _char_offset(stripped, chain.col_offset - shift)
    end = _char_offset(stripped, chain.end_col_offset - shift)
    rewritten = stripped[:start] + "f" + quote + "".join(pieces) + quote + stripped[end:]
    return (rewritten, others) if is_valid(rewritten) else None


def _is_add(node: ast.AST) -> bool:
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)


def _is_text(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _flatten(node: ast.AST) -> list[ast.AST]:
    if _is_add(node):
        return _flatten(node.left) + _flatten(node.right)
    return [node]


def _segment(source: str, node: ast.AST, shift: int) -> str | None:
    if node.lineno != node.end_lineno:
        return None
    start = _char_offset(source, node.col_offset - shift)
    end = _char_offset(source, node.end_col_offset - shift)
    return source[start:end]


# ---------------------------------------------------------------------------
# Small line fixes
# ---------------------------------------------------------------------------


def add_colon(line: str) -> str | None:
    """``if x == 3`` becomes ``if x == 3:``."""
    code = syntax.code_part(line).rstrip()
    if not code.strip() or code.endswith(":"):
        return None
    comment = line[len(syntax.code_part(line)) :]
    return checked(code + ":" + ("  " + comment.strip() if comment.strip() else ""))


def close_brackets(line: str) -> str | None:
    """Add the closing brackets a line is missing, in the right order."""
    tokens, _ = syntax.tokenize(line)
    stack: list[str] = []
    pairs = {"(": ")", "[": "]", "{": "}"}
    for start, _length, kind in tokens:
        if kind != syntax.OPERATOR:
            continue
        char = line[start]
        if char in pairs:
            stack.append(pairs[char])
        elif char in ")]}" and stack and stack[-1] == char:
            stack.pop()
    if not stack:
        return None
    code = syntax.code_part(line).rstrip()
    return checked(code + "".join(reversed(stack)))


def straighten_quotes(line: str) -> str | None:
    """Turn curly quotes copied from documents into straight ones."""
    fixed = re.sub("[\u201c\u201d\u201e\u201f\u2033]", '"', line)
    fixed = re.sub("[\u2018\u2019\u201a\u201b\u2032]", "'", fixed)
    return checked(fixed) if fixed != line else None


def print_call(line: str) -> str | None:
    """``print "hi"`` becomes ``print("hi")``."""
    match = re.match(r"^\s*print\s+(?!\()(.+?)\s*$", line)
    return checked(f"print({match.group(1)})") if match else None


def range_loop(line: str) -> str | None:
    """``for i in 5:`` becomes ``for i in range(5):``."""
    match = re.match(r"^\s*(for\s+.+?\s+in\s+)(.+?)(\s*:.*)$", line)
    if not match or match.group(2).startswith("range("):
        return None
    return checked(f"{match.group(1)}range({match.group(2)}){match.group(3)}")


def double_equals(line: str) -> str | None:
    """Turn the single ``=`` in a condition into ``==``."""
    code = syntax.code_part(line)
    singles = [m.start() for m in re.finditer(r"(?<![=!<>:+\-*/%&|^@])=(?!=)", code)]
    if len(singles) != 1:
        return None
    position = singles[0]
    return checked(line[:position] + "==" + line[position + 1 :])


def replace_word(line: str, old: str, new: str, column: int | None = None) -> str | None:
    """Replace the name *old* with *new*, preferring the one at *column*."""
    matches = list(re.finditer(rf"(?<![\w.]){re.escape(old)}(?!\w)", line))
    if not matches:
        matches = list(re.finditer(rf"(?<!\w){re.escape(old)}(?!\w)", line))
    if not matches:
        return None
    chosen = matches[0]
    if column is not None:
        chosen = min(matches, key=lambda match: abs(match.start() - column))
    return checked(line[: chosen.start()] + new + line[chosen.end() :])


def with_indent(line: str, indent: str) -> str:
    """*line* with its indentation replaced (used to show indentation fixes)."""
    return indent + line.lstrip()
