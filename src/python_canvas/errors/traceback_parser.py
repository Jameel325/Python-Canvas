"""Reading the traceback text that Python prints when a program stops.

This is the fallback for when the launcher's report isn't available. It
handles normal tracebacks, chained ones ("During handling of the above
exception..."), syntax errors (which have no "Traceback" line) and runaway
recursion ("[Previous line repeated 996 more times]"). Only the last error
in the text is returned, because that is the one that stopped the program.
"""

from __future__ import annotations

import re

from python_canvas.errors.model import ErrorInfo, Frame

_HEADER = "Traceback (most recent call last):"
_FRAME = re.compile(r'^\s*File "(?P<file>.+)", line (?P<line>\d+)(?:, in (?P<name>.+))?\s*$')
_REPEATED = re.compile(r"^\s*\[Previous line repeated (?P<count>\d+) more times?\]\s*$")
_ERROR_LINE = re.compile(r"^(?P<type>[A-Za-z_][\w.]*)(?::\s?(?P<message>.*))?$")
_CARETS = re.compile(r"^\s*[~^]+[~^\s]*$")
_CHAIN_MARKERS = (
    "During handling of the above exception, another exception occurred:",
    "The above exception was the direct cause of the following exception:",
)


def parse_traceback(text: str) -> ErrorInfo | None:
    """Return the last error in *text*, or ``None`` if there isn't one."""
    lines = text.replace("\r\n", "\n").split("\n")
    error_index = _find_error_line(lines)
    if error_index is None:
        return None
    match = _ERROR_LINE.match(lines[error_index])
    assert match is not None
    type_name = match.group("type").rsplit(".", 1)[-1]
    message = (match.group("message") or "").strip()
    # A message can continue over several lines.
    extra = [line for line in lines[error_index + 1 :] if line.strip()]
    if extra:
        message = "\n".join([message, *extra]).strip()

    start = _block_start(lines, error_index)
    frames, repeated, syntax_location = _read_frames(lines[start:error_index])
    info = ErrorInfo(type_name=type_name, message=message, frames=frames, repeated=repeated)
    if syntax_location is not None:
        info.syntax_location = syntax_location
    return info


def _find_error_line(lines: list[str]) -> int | None:
    """The index of the final "SomeError: message" line."""
    last_frame = max((i for i, line in enumerate(lines) if _FRAME.match(line)), default=-1)
    if last_frame < 0:
        return None  # without any "File ..." line this isn't a traceback
    candidates = range(len(lines) - 1, last_frame, -1)
    found = None
    for index in candidates:
        line = lines[index]
        if not line or line.startswith((" ", "\t")):
            continue
        if _ERROR_LINE.match(line) and not _CARETS.match(line):
            found = index
    # ``found`` ends as the first matching line after the last frame, so a
    # message that spans several lines keeps its first line as the error line.
    return found


def _block_start(lines: list[str], error_index: int) -> int:
    """Where the traceback of the final error begins."""
    for index in range(error_index - 1, -1, -1):
        stripped = lines[index].strip()
        if stripped == _HEADER or stripped in _CHAIN_MARKERS:
            return index + 1
    return 0


def _read_frames(lines: list[str]) -> tuple[list[Frame], int, Frame | None]:
    frames: list[Frame] = []
    repeated = 0
    syntax_location: Frame | None = None
    index = 0
    while index < len(lines):
        match = _FRAME.match(lines[index])
        repeat = _REPEATED.match(lines[index])
        if repeat:
            repeated += int(repeat.group("count"))
            index += 1
            continue
        if not match:
            index += 1
            continue
        frame = Frame(
            file=match.group("file"), line=int(match.group("line")), name=match.group("name") or "", stripped=True
        )
        index += 1
        # The source line, shown with four extra spaces of indentation.
        if index < len(lines) and not _FRAME.match(lines[index]) and lines[index].startswith("    "):
            shown = lines[index][4:]
            frame.code = shown
            index += 1
            if index < len(lines) and _CARETS.match(lines[index]) and lines[index].strip():
                carets = lines[index][4:]
                marked = [i for i, ch in enumerate(carets) if ch in "^~"]
                if marked:
                    frame.column = marked[0]
                    frame.end_column = marked[-1] + 1
                index += 1
        if match.group("name") is None:
            syntax_location = frame  # syntax errors have no ", in <name>"
        else:
            frames.append(frame)
    return frames, repeated, syntax_location
