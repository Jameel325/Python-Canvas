"""From a finished run to an explanation."""

from __future__ import annotations

from pathlib import Path

from python_canvas.errors.explain import Context, Explanation, explain
from python_canvas.errors.model import ErrorInfo, Frame, is_user_file
from python_canvas.errors.traceback_parser import parse_traceback


def error_from_report(report: dict, project: Path) -> ErrorInfo:
    """Turn the launcher's report into an :class:`ErrorInfo`."""
    frames = [
        Frame(
            file=str(item.get("file") or ""),
            line=int(item.get("line") or 0),
            name=str(item.get("name") or ""),
            code=str(item.get("code") or ""),
            column=item.get("col"),
            end_column=item.get("end_col"),
            end_line=item.get("end_line"),
            user=bool(item.get("user")),
        )
        for item in report.get("frames") or []
    ]
    info = ErrorInfo(
        type_name=str(report.get("type") or "Exception"),
        message=str(report.get("message") or ""),
        frames=frames,
        values=dict(report.get("values") or {}),
        attributes=dict(report.get("attributes") or {}),
        repeated=int(report.get("omitted_frames") or 0),
        from_report=True,
    )
    shown = str(report.get("shown") or "")
    prefix = info.type_name + ": "
    if shown.startswith(prefix) and len(shown) > len(prefix) + len(info.message) - 1:
        info.message = shown[len(prefix) :]
    syntax = report.get("syntax")
    if isinstance(syntax, dict):
        line = int(syntax.get("line") or 0)
        offset = syntax.get("offset")
        end_offset = syntax.get("end_offset")
        same_line = syntax.get("end_line") in (None, line)
        file = str(syntax.get("file") or "")
        info.syntax_location = Frame(
            file=file,
            line=line,
            code=str(syntax.get("text") or "").rstrip("\r\n"),
            column=offset - 1 if isinstance(offset, int) and offset > 0 else None,
            end_column=end_offset - 1 if isinstance(end_offset, int) and end_offset > 0 and same_line else None,
            user=is_user_file(file, project),
        )
        # For syntax errors, str(error) adds "(file, line N)"; Python shows only the message.
        info.message = str(syntax.get("message") or info.message)
    return info


def attach_source(info: ErrorInfo, context: Context) -> None:
    """Swap the indentation-free lines from traceback text for the real source
    lines, moving the column positions to match."""
    frames = list(info.frames)
    if info.syntax_location is not None:
        frames.append(info.syntax_location)
    for frame in frames:
        if not frame.stripped:
            continue
        full = context.line(frame.file, frame.line)
        if full and full.strip() == frame.code.strip():
            indent = len(full) - len(full.lstrip())
            if frame.column is not None:
                frame.column += indent
            if frame.end_column is not None:
                frame.end_column += indent
            frame.code = full
        frame.stripped = False


def analyze(stderr: str, report: dict | None, project: Path, script: Path) -> tuple[ErrorInfo, Explanation] | None:
    """Explain why a run stopped, or return ``None`` if it wasn't an error."""
    context = Context(project, script)
    if report:
        info = error_from_report(report, project)
    else:
        parsed = parse_traceback(stderr)
        if parsed is None:
            return None
        info = parsed
        info.mark_user_frames(project)
        attach_source(info, context)
    return info, explain(info, context)
