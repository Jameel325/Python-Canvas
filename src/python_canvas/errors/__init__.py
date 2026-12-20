"""Explaining Python's errors in plain English.

When a program stops with an error, Python Canvas finds out what happened in
one of two ways:

* the launcher's report (see ``python_canvas/launcher``), which includes the
  exact failing expression and the values involved, or
* if no report arrived, the traceback text Python printed
  (:mod:`.traceback_parser`).

Both give an :class:`~.model.ErrorInfo`. :func:`~.explain.explain` then picks
the rule that fits the error and writes an :class:`~.explain.Explanation`:
what went wrong, the likely cause and how to fix it, next to Python's own
message.
"""

from python_canvas.errors.analysis import analyze
from python_canvas.errors.explain import Explanation, explain
from python_canvas.errors.model import ErrorInfo, Frame

__all__ = ["ErrorInfo", "Explanation", "Frame", "analyze", "explain"]
