"""What is known about an error that stopped a program."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

#: Error types that mean Python couldn't read the code at all.
SYNTAX_TYPES = frozenset({"SyntaxError", "IndentationError", "TabError"})


@dataclass
class Frame:
    """One step of a traceback: a line that was running when the error happened."""

    file: str
    line: int
    name: str = ""
    #: The whole source line, including its indentation.
    code: str = ""
    #: Where the failing expression starts and ends on the line (from 0), if known.
    column: int | None = None
    end_column: int | None = None
    end_line: int | None = None
    #: True for the learner's own files (not Python's or a package's).
    user: bool = False
    #: True when ``code`` and the columns are relative to the line with its
    #: indentation removed, which is how Python prints tracebacks.
    stripped: bool = False

    @property
    def path(self) -> Path:
        return Path(self.file)


@dataclass
class ErrorInfo:
    """An error, from the launcher's report or from traceback text."""

    type_name: str
    message: str = ""
    frames: list[Frame] = field(default_factory=list)
    #: For syntax errors: where Python stopped reading.
    syntax_location: Frame | None = None
    #: Variables used on the failing line, as described by the launcher:
    #: ``{"tries": {"type": "int", "repr": "2"}}``.
    values: dict[str, dict] = field(default_factory=dict)
    #: Extra details of the error, such as the missing file's name.
    attributes: dict[str, object] = field(default_factory=dict)
    #: How many times the last line repeated (for runaway recursion).
    repeated: int = 0
    #: True when the details came from the launcher's report.
    from_report: bool = False

    @property
    def is_syntax_error(self) -> bool:
        return self.type_name in SYNTAX_TYPES

    @property
    def python_says(self) -> str:
        """Python's own last line, such as ``TypeError: ...``."""
        return f"{self.type_name}: {self.message}" if self.message else self.type_name

    @property
    def user_frame(self) -> Frame | None:
        """The last line of the learner's own code that was running."""
        return next((frame for frame in reversed(self.frames) if frame.user), None)

    @property
    def location(self) -> Frame | None:
        """Where to point the learner: for syntax errors in their own files,
        where Python stopped reading; otherwise the last line of their code."""
        if self.is_syntax_error and self.syntax_location is not None and self.syntax_location.user:
            return self.syntax_location
        return self.user_frame or (self.syntax_location if self.is_syntax_error else None)

    def mark_user_frames(self, project: Path) -> None:
        """Decide which frames belong to the learner (used for traceback text)."""
        for frame in self.frames:
            frame.user = is_user_file(frame.file, project)
        if self.syntax_location is not None:
            self.syntax_location.user = is_user_file(self.syntax_location.file, project)


_HOUSEKEEPING = frozenset({".venv", "venv", "env", "__pycache__"})


def is_user_file(filename: str, project: Path) -> bool:
    """True for files inside the project that the learner wrote (not the
    project's environment or installed packages)."""
    if not filename or filename.startswith("<"):
        return False
    path = os.path.normcase(os.path.abspath(filename))
    root = os.path.normcase(os.path.abspath(str(project)))
    if not path.startswith(root + os.sep):
        return False
    parts = path[len(root) + 1 :].split(os.sep)
    return parts[0] not in _HOUSEKEEPING and "site-packages" not in parts
