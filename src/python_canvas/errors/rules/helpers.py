"""Small helpers shared by the explanation rules."""

from __future__ import annotations

import ast
import re

from python_canvas.errors.explain import Context
from python_canvas.errors.model import ErrorInfo, Frame


def line_of(context: Context, location: Frame | None) -> str:
    """The whole source line where the error happened."""
    if location is None:
        return ""
    return location.code or context.line(location.file, location.line)


def failing_part(context: Context, location: Frame | None) -> str:
    """The part of the line Python marked as failing (or the whole line)."""
    line = line_of(context, location)
    if location is not None and location.column is not None and location.end_column is not None:
        if location.end_column > location.column and (location.end_line in (None, location.line)):
            return line[location.column : location.end_column]
    return line.strip()


def values_of_type(info: ErrorInfo, *type_names: str) -> list[tuple[str, dict]]:
    return [(name, value) for name, value in info.values.items() if value.get("type") in type_names]


def first_word(line: str) -> str:
    match = re.match(r"\s*([A-Za-z_]\w*)", line)
    return match.group(1) if match else ""


def assignments(source: str) -> dict[str, list[tuple[int, bool]]]:
    """Every name the code gives a value to, with the line numbers and
    whether each happens at the top level of the file (not in a function)."""
    found: dict[str, list[tuple[int, bool]]] = {}
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return found

    def add(name: str, line: int, top: bool) -> None:
        found.setdefault(name, []).append((line, top))

    def visit(node: ast.AST, top: bool) -> None:
        for child in ast.iter_child_nodes(node):
            inside_function = isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                add(child.name, child.lineno, top)
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                add(child.id, child.lineno, top)
            elif isinstance(child, ast.arg):
                add(child.arg, child.lineno, False)
            elif isinstance(child, ast.alias):
                add((child.asname or child.name).split(".")[0], getattr(child, "lineno", 0) or 0, top)
            elif isinstance(child, ast.ExceptHandler) and child.name:
                add(child.name, child.lineno, top)
            visit(child, top and not inside_function and not isinstance(child, ast.ClassDef))

    visit(tree, True)
    return found


def is_defined(source: str, name: str) -> bool:
    return name in assignments(source)
