"""Finding the Python that runs the learner's code (the "runtime").

Python Canvas ships with its own copy of Python, so learners never have to
install one, and it never uses any other Python on the computer. The runtime
is looked for in this order:

1. The ``PYTHON_CANVAS_RUNTIME`` environment variable, if set. It can point to
   a Python executable or to a folder containing one. This is meant for
   development and automated tests.
2. A ``runtime`` folder next to the app (in a packaged app, next to the
   executable; when running from source, at the top of the repository, where
   ``tools/fetch_runtime.py`` puts it).
3. When running from source only: the Python that is running Python Canvas.

A Python found on the ``PATH`` is never used.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

RUNTIME_ENV_VAR = "PYTHON_CANVAS_RUNTIME"

#: Environment variables that could make the runtime load another Python's
#: files or settings. They are removed before starting any Python.
_UNSAFE_VARIABLES = (
    "PYTHONHOME",
    "PYTHONPATH",
    "PYTHONSTARTUP",
    "PYTHONEXECUTABLE",
    "PYTHONUSERBASE",
    "PYTHONSAFEPATH",
    "PYTHONINSPECT",
    "PYTHONBREAKPOINT",
    "PYTHONPLATLIBDIR",
    "PYTHONWARNINGS",
    "PYTHONDEVMODE",
    "PYTHONTRACEMALLOC",
    "VIRTUAL_ENV",
    "VIRTUAL_ENV_PROMPT",
    "CONDA_PREFIX",
    "CONDA_DEFAULT_ENV",
    "CONDA_PYTHON_EXE",
    "__PYVENV_LAUNCHER__",
    "PIP_TARGET",
    "PIP_PREFIX",
    "PIP_USER",
    "PIP_REQUIRE_VIRTUALENV",
    RUNTIME_ENV_VAR,
)


class RuntimeNotFoundError(Exception):
    """No usable Python was found. ``str(error)`` explains what to do."""


@dataclass(frozen=True)
class Runtime:
    """A Python installation that can run learners' code."""

    executable: Path
    #: Where it was found: "override", "bundled" or "app".
    source: str


@dataclass(frozen=True)
class RuntimeInfo:
    """Details reported by the runtime itself."""

    version: tuple[int, int, int]
    #: The real interpreter behind the runtime. Virtual environments record
    #: its folder, which is how Python Canvas recognises its own environments.
    base_executable: Path

    @property
    def short_version(self) -> str:
        """For example ``"3.15"``."""
        return f"{self.version[0]}.{self.version[1]}"

    @property
    def full_version(self) -> str:
        return ".".join(str(part) for part in self.version)


def is_frozen() -> bool:
    """True when running as a packaged app rather than from source."""
    return bool(getattr(sys, "frozen", False))


def app_folder() -> Path:
    """The folder that holds the app: next to the executable when packaged,
    the top of the repository when running from source."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def interpreter_in(location: Path) -> Path | None:
    """The Python executable inside *location* (a folder from a
    python-build-standalone download, or a Python executable itself)."""
    if location.is_file():
        return location
    if sys.platform == "win32":
        candidates = [location / "python.exe", location / "python" / "python.exe"]
    else:
        candidates = [
            location / "bin" / "python3",
            location / "python" / "bin" / "python3",
            location / "bin" / "python",
        ]
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def find_runtime(environ: Mapping[str, str] | None = None, app_dir: Path | None = None) -> Runtime:
    """Find the Python to use for learners' code (see the module description)."""
    environ = os.environ if environ is None else environ
    override = environ.get(RUNTIME_ENV_VAR, "").strip()
    if override:
        executable = interpreter_in(Path(override).expanduser())
        if executable is None:
            raise RuntimeNotFoundError(f"{RUNTIME_ENV_VAR} is set to {override}, but there is no Python there.")
        return Runtime(executable.absolute(), "override")

    bundled = interpreter_in((app_dir or app_folder()) / "runtime")
    if bundled is not None:
        return Runtime(bundled.absolute(), "bundled")

    if not is_frozen():
        return Runtime(Path(sys.executable).absolute(), "app")

    raise RuntimeNotFoundError(
        "Python Canvas couldn't find its built-in Python. Reinstalling Python Canvas should fix this."
    )


def clean_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """A copy of the environment that is safe for starting the runtime.

    Settings that could make Python load another installation's files are
    removed, and output is set to unbuffered UTF-8 so text appears as soon as
    it is printed and every language displays correctly.
    """
    environment = dict(os.environ if base is None else base)
    for name in list(environment):
        if name.upper() in _UNSAFE_VARIABLES:
            del environment[name]
    environment.update(
        {
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHON_COLORS": "0",
        }
    )
    return environment


PROBE_CODE = "import json, sys; print(json.dumps([list(sys.version_info[:3]), sys._base_executable]))"


def probe_runtime(runtime: Runtime, timeout: float = 60) -> RuntimeInfo:
    """Ask the runtime for its version and real interpreter path."""
    try:
        completed = subprocess.run(
            [str(runtime.executable), "-I", "-c", PROBE_CODE],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=clean_environment(),
            creationflags=_no_window_flag(),
        )
        version, base = json.loads(completed.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
        raise RuntimeNotFoundError(
            f"Python Canvas's built-in Python at {runtime.executable} didn't start. "
            "Reinstalling Python Canvas should fix this."
        ) from error
    return RuntimeInfo(version=tuple(version), base_executable=Path(base))


def _no_window_flag() -> int:
    """On Windows, stop helper processes from flashing a console window."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
