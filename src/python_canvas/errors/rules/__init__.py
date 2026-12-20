"""The explanation rules, grouped by kind of error.

Importing this package registers every rule with :func:`..explain.rule`.
The order of the modules matters a little: rules registered for every error
type (``"*"``) run before the ones for a specific type.
"""

from python_canvas.errors.rules import (  # noqa: F401
    general,
    imports,
    lookups,
    names,
    other,
    syntax_rules,
    types,
    values,
)
