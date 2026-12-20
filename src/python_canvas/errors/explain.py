"""Choosing and writing the explanation for an error.

Rules are small functions, grouped by error type in ``errors/rules``. Each
looks at the error and either returns an :class:`Explanation` or ``None``
when it doesn't apply. The first rule that applies wins; errors that no rule
covers get a general description of their type (see ``errors/generic.py``).

Explanations are written in plain, friendly English: a short title saying
what went wrong, then two or three sentences on the likely cause and the
fix. Parts in backticks are shown as code.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from python_canvas.errors.model import ErrorInfo, Frame

log = logging.getLogger(__name__)


@dataclass
class Explanation:
    """A plain-English explanation of one error."""

    title: str
    body: str
    #: A corrected version of the failing line, if there's a clear one.
    fix: str | None = None
    #: A second, shorter way to fix it, such as "or use `str(tries)`".
    alternative: str | None = None
    #: Python's own last line, such as ``TypeError: ...``.
    python_says: str = ""
    error_type: str = ""
    #: Where it happened in the learner's code.
    file: Path | None = None
    line: int | None = None
    column: int | None = None
    end_column: int | None = None
    #: Set by rules that already checked their fix themselves.
    fix_checked: bool = False
    #: A well-known package that would fix the error by being installed.
    install_package: str | None = None


class Context:
    """What rules may look at besides the error: the learner's files."""

    def __init__(self, project: Path, script: Path) -> None:
        self.project = project
        self.script = script
        self._sources: dict[str, str] = {}
        self._project_files: list[Path] | None = None

    def source(self, path: str | Path) -> str:
        """The text of a file, or ``""`` if it can't be read."""
        key = str(path)
        if key not in self._sources:
            try:
                self._sources[key] = Path(path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                self._sources[key] = ""
        return self._sources[key]

    def line(self, path: str | Path, number: int) -> str:
        lines = self.source(path).splitlines()
        return lines[number - 1] if 0 < number <= len(lines) else ""

    @property
    def script_source(self) -> str:
        return self.source(self.script)

    def uses_input(self, frame: Frame | None = None) -> bool:
        """True when the program reads typing with ``input()``."""
        sources = [self.script_source]
        if frame is not None:
            sources.append(self.source(frame.file))
        return any("input(" in text for text in sources)

    def project_files(self) -> list[Path]:
        """Files in the project (without housekeeping folders), for suggestions."""
        if self._project_files is None:
            from python_canvas.core.files import is_hidden

            found: list[Path] = []
            for folder, subfolders, names in os.walk(self.project):
                subfolders[:] = [name for name in subfolders if not is_hidden(name)]
                found.extend(Path(folder) / name for name in names if not is_hidden(name))
                if len(found) > 3000:
                    break
            self._project_files = found
        return self._project_files


Rule = Callable[[ErrorInfo, Context, Frame | None], Explanation | None]
_RULES: dict[str, list[Rule]] = {}


def rule(*type_names: str) -> Callable[[Rule], Rule]:
    """Register a rule for the given error types (``"*"`` means every type)."""

    def register(function: Rule) -> Rule:
        for type_name in type_names:
            _RULES.setdefault(type_name, []).append(function)
        return function

    return register


def explain(info: ErrorInfo, context: Context) -> Explanation:
    """The best explanation for *info*."""
    from python_canvas.errors import generic, rules  # noqa: F401 (registers the rules)
    from python_canvas.errors.fixes import checked

    location = info.location
    explanation = None
    for candidate in _RULES.get("*", []) + _RULES.get(info.type_name, []):
        try:
            explanation = candidate(info, context, location)
        except Exception:  # a rule must never stop the app from explaining
            log.exception("Error explanation rule %s failed", candidate.__name__)
            explanation = None
        if explanation is not None:
            break
    if explanation is None:
        explanation = generic.explanation_for(info)
    explanation.python_says = info.python_says
    explanation.error_type = info.type_name
    if explanation.fix and not explanation.fix_checked:
        explanation.fix = checked(explanation.fix)
        original = (location.code or context.line(location.file, location.line)) if location else ""
        if explanation.fix is not None and explanation.fix.strip() == original.strip():
            explanation.fix = None  # a "fix" that changes nothing would only confuse
    if location is not None:
        explanation.file = Path(location.file)
        explanation.line = location.line
        explanation.column = location.column
        explanation.end_column = location.end_column
    return explanation
