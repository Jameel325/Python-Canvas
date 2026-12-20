"""Starts a learner's program for Python Canvas.

This file runs inside the project's own Python, not inside Python Canvas::

    <project python> -u -X utf8 launcher.py <path to the program>

It makes the program behave exactly as if it had been started with
``python program.py``, and adds two things:

1. ``input()`` tells Python Canvas when the program is waiting for the learner
   to type, so the input box can light up.
2. If an error stops the program, the usual traceback is printed and a short
   report is sent to Python Canvas with the error's details and the values of
   the variables on the line that failed. Python Canvas uses it to explain the
   error in plain English.

Messages to Python Canvas travel in the program's standard output between
marker characters, with a random token the program can't guess (see
``python_canvas/core/channel.py``).

Only the standard library may be used here, and the code must work on every
Python version that Python Canvas supports.
"""

import builtins
import os
import sys

_CHANNEL_VARIABLE = "PYTHON_CANVAS_CHANNEL"
_PROJECT_VARIABLE = "PYTHON_CANVAS_PROJECT"
_MARK = "\x1e"
_LAUNCHER = os.path.normcase(os.path.abspath(__file__))
_SIMPLE_TYPES = (bool, int, float, complex, str, bytes, type(None))
_CONTAINER_TYPES = (list, tuple, set, frozenset, dict, range)


class _Channel:
    """Sends messages to Python Canvas."""

    def __init__(self, token):
        self.token = token
        self.stream = sys.__stdout__

    def send(self, message):
        if not self.token or self.stream is None:
            return
        import json

        try:
            data = json.dumps(message, ensure_ascii=True)
            self.stream.write(_MARK + self.token + ":" + data + _MARK)
            self.stream.flush()
        except Exception:
            pass


def _install_input(channel):
    original = builtins.input

    def input(prompt=""):  # noqa: A001 (deliberately replaces the built-in)
        if not channel.token:
            return original(prompt)
        try:
            sys.stdout.flush()
        except Exception:
            pass
        channel.send({"type": "input", "prompt": str(prompt)})
        return original()

    input.__doc__ = original.__doc__
    builtins.input = input


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


def _is_hidden_frame(filename):
    """Frames from this launcher and from runpy are hidden from tracebacks,
    so learners see the same traceback as with ``python program.py``."""
    if not filename:
        return False
    normal = os.path.normcase(os.path.abspath(filename)) if not filename.startswith("<") else filename
    return normal == _LAUNCHER or filename in ("<frozen runpy>",) or os.path.basename(filename) == "runpy.py"


def _hide_frames(summary):
    """Remove hidden frames from a ``TracebackException`` and its chained errors."""
    import traceback

    seen = set()
    pending = [summary]
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        kept = [frame for frame in current.stack if not _is_hidden_frame(frame.filename)]
        current.stack = traceback.StackSummary.from_list(kept)
        pending.append(getattr(current, "__cause__", None))
        pending.append(getattr(current, "__context__", None))
        pending.extend(getattr(current, "exceptions", None) or [])


class _ErrorReporter:
    def __init__(self, channel, project, script):
        self.channel = channel
        self.project = os.path.normcase(os.path.abspath(project))
        self.script = script

    def hook(self, error_type, error, trace):
        import traceback

        try:
            summary = traceback.TracebackException(error_type, error, trace)
            _hide_frames(summary)
            sys.stderr.write("".join(summary.format()))
            sys.stderr.flush()
        except Exception:
            sys.__excepthook__(error_type, error, trace)
        try:
            self.channel.send({"type": "error", "report": self.report(error, trace)})
        except Exception:
            pass

    # -- The report ----------------------------------------------------------

    def is_user_file(self, filename):
        if not filename or filename.startswith("<"):
            return False
        path = os.path.normcase(os.path.abspath(filename))
        if not path.startswith(self.project + os.sep):
            return False
        parts = path[len(self.project) + 1 :].split(os.sep)
        return parts[0] not in (".venv", "venv", "env", "__pycache__") and "site-packages" not in parts

    def report(self, error, trace):
        import linecache
        import traceback

        frames = []
        user_frame = None
        user_position = None
        walked = [frame for frame, _ in traceback.walk_tb(trace)]
        summaries = traceback.extract_tb(trace)
        for frame, summary in zip(walked, summaries, strict=False):
            if _is_hidden_frame(summary.filename):
                continue
            line_text = linecache.getline(summary.filename, summary.lineno or 0).rstrip("\r\n")
            end_line = getattr(summary, "end_lineno", None)
            end_text = line_text
            if end_line and end_line != summary.lineno:
                end_text = linecache.getline(summary.filename, end_line).rstrip("\r\n")
            # Python reports columns as byte offsets; convert them to
            # character positions so they match the text in the editor.
            column = _char_offset(line_text, getattr(summary, "colno", None))
            end_column = _char_offset(end_text, getattr(summary, "end_colno", None))
            user = self.is_user_file(summary.filename)
            frames.append(
                {
                    "file": summary.filename,
                    "line": summary.lineno,
                    "end_line": end_line,
                    "col": column,
                    "end_col": end_column,
                    "name": summary.name,
                    "code": line_text or (summary.line or ""),
                    "user": user,
                }
            )
            if user:
                user_frame = frame
                user_position = (line_text, summary.lineno, end_line, column, end_column)

        omitted = 0
        if len(frames) > 50:
            omitted = len(frames) - 50
            frames = frames[:10] + frames[-40:]

        try:
            # The final line as Python prints it, including hints such as
            # "Did you mean: 'print'?" that aren't part of str(error).
            shown = "".join(traceback.TracebackException.from_exception(error).format_exception_only()).strip()
        except Exception:
            shown = ""
        report = {
            "type": type(error).__name__,
            "module": type(error).__module__,
            "message": _shorten(_safe_str(error), 2000),
            "shown": _shorten(shown.splitlines()[-1] if shown else "", 2000),
            "frames": frames,
            "omitted_frames": omitted,
            "attributes": _error_attributes(error),
            "values": {},
        }
        if isinstance(error, SyntaxError):
            report["syntax"] = {
                "file": error.filename,
                "line": error.lineno,
                "offset": error.offset,
                "end_line": getattr(error, "end_lineno", None),
                "end_offset": getattr(error, "end_offset", None),
                "text": error.text,
                "message": error.msg,
            }
        if user_frame is not None:
            report["values"] = _values_on_line(user_frame, *user_position)
        return report


def _error_attributes(error):
    attributes = {}
    for name in ("name", "filename", "errno", "strerror", "path"):
        value = getattr(error, name, None)
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            attributes[name] = _shorten(str(value), 300)
    obj = getattr(error, "obj", None) if isinstance(error, AttributeError) else None
    if obj is not None:
        attributes["object_type"] = type(obj).__name__
        if isinstance(obj, type(sys)):
            attributes["object_file"] = getattr(obj, "__file__", None) or ""
    module_name = attributes.get("name")
    if isinstance(error, ImportError) and module_name:
        top = module_name.split(".")[0]
        attributes["is_stdlib"] = top in getattr(sys, "stdlib_module_names", ())
    return attributes


def _char_offset(line, byte_offset):
    """Turn a byte offset within *line* (UTF-8) into a character offset."""
    if byte_offset is None:
        return None
    try:
        return len(line.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore"))
    except Exception:
        return byte_offset


def _values_on_line(frame, line_text, line, end_line, start, end):
    """The values of the variables used in the part of the line that failed."""
    code = line_text
    if line_text and start is not None and end is not None and end_line == line and end > start:
        code = line_text[start:end]
    values = {}
    for name in _names_in(code)[:12]:
        if name in frame.f_locals:
            value = frame.f_locals[name]
        elif name in frame.f_globals:
            value = frame.f_globals[name]
        else:
            continue
        values[name] = _describe(value)
    return values


def _names_in(code):
    """Variable names used in a piece of code, in order, without attribute
    names (the ``append`` in ``items.append``)."""
    import io
    import keyword
    import tokenize

    names = []
    previous = None
    try:
        for token in tokenize.generate_tokens(io.StringIO(code.strip()).readline):
            if (
                token.type == tokenize.NAME
                and not keyword.iskeyword(token.string)
                and previous != "."
                and token.string not in names
            ):
                names.append(token.string)
            if token.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
                previous = token.string
    except (tokenize.TokenError, SyntaxError, ValueError):
        pass
    return names


def _describe(value):
    """A short, safe description of a value. Only built-in types are shown in
    full, so a learner's own ``__repr__`` methods never run here."""
    kind = type(value)
    info = {"type": kind.__name__}
    if kind.__module__ not in ("builtins", "__main__"):
        info["module"] = kind.__module__
    if isinstance(value, type(sys)):
        info["type"] = "module"
        info["file"] = getattr(value, "__file__", None) or ""
        return info
    if callable(value) and not isinstance(value, type):
        info["callable"] = True
    if kind in _SIMPLE_TYPES:
        info["repr"] = _short_repr(value)
        if kind in (str, bytes):
            info["length"] = len(value)
    elif kind in _CONTAINER_TYPES:
        import itertools

        info["length"] = len(value)
        if kind is range:
            info["repr"] = repr(value)
        elif kind is dict:
            keys = list(itertools.islice(value, 10))
            if all(type(key) in _SIMPLE_TYPES for key in keys):
                info["keys"] = [_short_repr(key) for key in keys]
                values = list(itertools.islice(value.values(), 20))
                if all(type(item) in _SIMPLE_TYPES for item in values):
                    info["repr"] = _short_repr(value)
        else:
            items = list(itertools.islice(value, 20))
            if all(type(item) in _SIMPLE_TYPES for item in items):
                info["repr"] = _short_repr(value)
    return info


def _short_repr(value):
    import reprlib

    shortener = reprlib.Repr()
    shortener.maxstring = 60
    shortener.maxother = 60
    shortener.maxlist = shortener.maxtuple = shortener.maxset = 8
    shortener.maxdict = 6
    shortener.maxlevel = 2
    try:
        return shortener.repr(value)
    except Exception:
        return "<" + type(value).__name__ + ">"


def _safe_str(value):
    try:
        return str(value)
    except Exception:
        return ""


def _shorten(text, limit):
    return text if len(text) <= limit else text[: limit - 3] + "..."


# ---------------------------------------------------------------------------
# Starting the program
# ---------------------------------------------------------------------------


def _main():
    if len(sys.argv) < 2:
        sys.stderr.write("usage: launcher.py <program>\n")
        raise SystemExit(2)
    script = os.path.abspath(sys.argv[1])
    token = os.environ.pop(_CHANNEL_VARIABLE, "")
    project = os.environ.pop(_PROJECT_VARIABLE, "") or os.path.dirname(script)

    # Python put this launcher's folder first on the import path; put the
    # program's folder there instead, as ``python program.py`` would.
    script_folder = os.path.dirname(script)
    launcher_folder = os.path.dirname(_LAUNCHER)
    if sys.path and os.path.normcase(os.path.abspath(sys.path[0] or os.curdir)) == launcher_folder:
        sys.path[0] = script_folder
    else:
        sys.path.insert(0, script_folder)
    sys.argv = sys.argv[1:]

    channel = _Channel(token)
    _install_input(channel)
    sys.excepthook = _ErrorReporter(channel, project, script).hook

    import runpy

    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    _main()
