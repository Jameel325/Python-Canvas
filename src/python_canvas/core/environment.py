"""Each project's own Python environment.

Every project folder gets a virtual environment in a hidden ``.venv`` folder
(the same convention VS Code and uv use). Packages installed for one project
then never affect another project, or the rest of the computer.

The environment is created from Python Canvas's runtime the first time code
runs. If a ``.venv`` already exists but was made by a different Python, the
learner is asked before it is replaced (the old one goes to the Recycle Bin).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from python_canvas.core.runtime import Runtime, RuntimeInfo

VENV_FOLDER = ".venv"

MISSING = "missing"
READY = "ready"
BROKEN = "broken"
FOREIGN = "foreign"


@dataclass(frozen=True)
class EnvironmentStatus:
    state: str
    #: A sentence for the learner when the state isn't ``READY``.
    detail: str = ""


class ProjectEnvironment:
    """The ``.venv`` folder of one project."""

    def __init__(self, project: Path, runtime: Runtime, info: RuntimeInfo) -> None:
        self.project = project
        self.runtime = runtime
        self.info = info
        self.path = project / VENV_FOLDER

    @property
    def python(self) -> Path:
        """The environment's Python executable."""
        if sys.platform == "win32":
            return self.path / "Scripts" / "python.exe"
        return self.path / "bin" / "python"

    @property
    def scripts_folder(self) -> Path:
        """Where the environment keeps ``python``, ``pip`` and installed commands."""
        return self.python.parent

    def read_config(self) -> dict[str, str]:
        """The settings in ``pyvenv.cfg``, which every virtual environment has."""
        config: dict[str, str] = {}
        try:
            text = (self.path / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return config
        for line in text.splitlines():
            key, separator, value = line.partition("=")
            if separator:
                config[key.strip().lower()] = value.strip()
        return config

    def status(self) -> EnvironmentStatus:
        """Whether the environment exists and belongs to this runtime."""
        if not self.path.exists():
            return EnvironmentStatus(MISSING)
        config = self.read_config()
        if not config or not self.python.exists():
            return EnvironmentStatus(BROKEN, "This project's environment is incomplete.")
        home = config.get("home", "")
        if not home or not _same_folder(Path(home), self.info.base_executable.parent):
            return EnvironmentStatus(
                FOREIGN,
                "This project already has a .venv folder that was made by a different Python.",
            )
        version = config.get("version_info") or config.get("version") or ""
        if version and _major_minor(version) != self.info.version[:2]:
            return EnvironmentStatus(
                FOREIGN,
                f"This project's .venv folder was made for Python {version}, "
                f"but Python Canvas uses Python {self.info.short_version}.",
            )
        return EnvironmentStatus(READY)

    def create_arguments(self, with_pip: bool = True) -> list[str]:
        """Arguments for the runtime that create the environment."""
        arguments = ["-I", "-m", "venv"]
        if not with_pip:
            arguments.append("--without-pip")
        arguments.append(str(self.path))
        return arguments

    def activated_environment(self, base: dict[str, str]) -> dict[str, str]:
        """*base* with the environment switched on, as if it were activated, so
        that ``python`` and ``pip`` in programs and commands mean this one."""
        environment = dict(base)
        path_key = next((key for key in environment if key.upper() == "PATH"), "PATH")
        existing = environment.get(path_key, "")
        environment[path_key] = str(self.scripts_folder) + (os.pathsep + existing if existing else "")
        environment["VIRTUAL_ENV"] = str(self.path)
        return environment


def _same_folder(first: Path, second: Path) -> bool:
    def normal(path: Path) -> str:
        return os.path.normcase(os.path.normpath(str(path)))

    if normal(first) == normal(second):
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _major_minor(version: str) -> tuple[int, int] | None:
    parts = version.split(".")
    try:
        return int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return None
