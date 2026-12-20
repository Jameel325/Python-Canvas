"""Imports: modules that can't be found, and files that hide real modules."""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

from python_canvas.core.known_packages import package_for
from python_canvas.errors import fixes
from python_canvas.errors.describe import code
from python_canvas.errors.explain import Explanation, rule
from python_canvas.errors.model import is_user_file
from python_canvas.errors.rules.helpers import line_of

_STANDARD_MODULES = frozenset(getattr(sys, "stdlib_module_names", ()))


@rule("AttributeError", "ImportError")
def own_file_hides_a_module(info, context, location):
    """``random.py`` in the project makes ``import random`` load the
    learner's file instead of Python's module."""
    message = info.message
    path = None
    match = re.search(r"consider renaming '(.+?)'", message)
    if match:
        path = match.group(1)
    else:
        match = re.search(r"cannot import name '\w+' from '([\w.]+)' \((.+?)\)", message)
        if match and Path(match.group(2)).stem == match.group(1).split(".")[-1]:
            path = match.group(2)
        elif info.attributes.get("object_file"):
            module = re.match(r"module '([\w.]+)'", message)
            candidate = str(info.attributes["object_file"])
            if module and Path(candidate).stem == module.group(1):
                path = candidate
        else:
            # Without a hint from Python, look for a project file named like a
            # standard or well-known module.
            module = re.match(r"module '(\w+)' has no attribute", message)
            if module and (module.group(1) in _STANDARD_MODULES or package_for(module.group(1))):
                named = [p for p in context.project_files() if p.name == module.group(1) + ".py"]
                if named:
                    path = str(named[0])
    if not path or not is_user_file(path, context.project):
        return None
    file = Path(path)
    module = file.stem
    if file.name == "__init__.py":
        module = file.parent.name
    standard = module in _STANDARD_MODULES or "standard library" in message
    what = "Python's own" if standard else "the installed"
    return Explanation(
        f"Your file {file.name} is hiding {what} {module} module",
        f"Because your project has a file called {code(file.name)}, {code('import ' + module)} loads your file "
        f"instead of {what} {code(module)} module. Rename your file, for example to "
        f"{code(module + '_game.py')}, and the import will work again.",
    )


@rule("ModuleNotFoundError")
def module_not_found(info, context, location):
    match = re.match(r"No module named '([\w.]+)'(?:\. Did you mean: '([\w.]+)'\?)?", info.message)
    if not match:
        return None
    name, suggestion = match.groups()
    top = name.split(".")[0]
    line = line_of(context, location)
    if suggestion:
        return Explanation(
            f"There's no module called {name}",
            f"It looks like a typo for {code(suggestion)}.",
            fix=fixes.replace_word(line, name, suggestion),
        )
    own = sorted({path.stem for path in context.project_files() if path.suffix == ".py"})
    close_own = difflib.get_close_matches(top, own, n=1, cutoff=0.75)
    if close_own:
        return Explanation(
            f"There's no module called {name}",
            f"Your project has a file called {code(close_own[0] + '.py')}. To use it, write "
            f"{code('import ' + close_own[0])}.",
            fix=fixes.replace_word(line, top, close_own[0]),
        )
    package = package_for(top)
    if package is not None:
        named = f" The package to install is called {code(package)}." if package != top else ""
        return Explanation(
            f"The {top} package isn't installed",
            f"{code(top)} doesn't come with Python, so it has to be installed into this project before it can be "
            f"used.{named}",
            install_package=package,
        )
    close_standard = difflib.get_close_matches(top, sorted(_STANDARD_MODULES), n=1, cutoff=0.8)
    if close_standard:
        return Explanation(
            f"There's no module called {name}",
            f"It looks like a typo for {code(close_standard[0])}, which comes with Python.",
            fix=fixes.replace_word(line, top, close_standard[0]),
        )
    return Explanation(
        f"Python can't find a module called {name}",
        f"If {code(name)} is a package from the internet, it has to be installed into this project first. "
        f"If it's one of your own files, check that it's called {code(top + '.py')} and sits next to your program.",
    )


@rule("ImportError")
def cannot_import_name(info, context, location):
    match = re.match(r"cannot import name '(\w+)' from (?:partially initialized module )?'([\w.]+)'", info.message)
    if not match:
        return None
    name, module = match.groups()
    if "circular import" in info.message:
        return Explanation(
            "Two files are importing each other",
            f"{code(module)} was still loading when another file asked it for {code(name)}. This happens when two "
            "files import each other; move the code they share into a third file that both can import.",
        )
    return Explanation(
        f"{module} has nothing called {name}",
        f"Check the spelling of {code(name)}, including capital letters. It may also live in a different module "
        f"than {code(module)}.",
    )
