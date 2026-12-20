"""Rules that apply to every kind of error."""

from __future__ import annotations

from python_canvas.errors.describe import code
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.rules.helpers import line_of


@rule("*")
def raised_on_purpose(info, context, location):
    """``raise ValueError("Age can't be negative")`` in the learner's own code."""
    if info.is_syntax_error or location is None or not info.frames or info.frames[-1] is not location:
        return None
    line = line_of(context, location).strip()
    if not line.startswith("raise"):
        return None
    message = f" with the message \u201c{info.message}\u201d" if info.message else ""
    return Explanation(
        "Your code raised this error on purpose",
        f"Line {location.line} uses {code('raise')} to stop the program with a {code(info.type_name)}{message}. "
        "That's how a program reports a problem it can't deal with, so check why that line was reached.",
    )
