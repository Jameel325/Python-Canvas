"""Packages in a project: pip commands and the ``requirements.txt`` file.

Every package installed through Python Canvas is also written into the
project's ``requirements.txt``, so the same environment can be rebuilt on
another computer with ``pip install -r requirements.txt``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REQUIREMENTS = "requirements.txt"

_PIP = ["-m", "pip", "--disable-pip-version-check", "--no-input"]
_NAME_AT_START = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
#: Packages that every environment has; they aren't shown as installed by the learner.
_BUILT_IN = {"pip", "setuptools", "wheel"}


def normalize(name: str) -> str:
    """The standard comparable form of a package name (``Py_Game`` -> ``py-game``)."""
    return re.sub(r"[-_.]+", "-", name).lower().strip()


def is_valid_name(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?", name.strip()))


# -- pip commands (arguments for the project's Python) --------------------------


def preview_arguments(requirement: str) -> list[str]:
    """Ask pip what installing *requirement* would install, without installing."""
    return [*_PIP, "install", "--dry-run", "--quiet", "--report", "-", requirement]


def install_arguments(requirement: str) -> list[str]:
    return [*_PIP, "install", requirement]


def install_requirements_arguments(project: Path) -> list[str]:
    return [*_PIP, "install", "-r", str(project / REQUIREMENTS)]


def list_arguments() -> list[str]:
    return [*_PIP, "list", "--format=json"]


def parse_preview(output: str) -> list[tuple[str, str]]:
    """The ``(name, version)`` pairs from pip's dry-run report."""
    start = output.find("{")
    if start < 0:
        return []
    try:
        report = json.loads(output[start : output.rfind("}") + 1])
    except ValueError:
        return []
    found = []
    for item in report.get("install", []):
        metadata = item.get("metadata", {})
        if metadata.get("name"):
            found.append((metadata["name"], str(metadata.get("version", ""))))
    return found


def parse_installed(output: str) -> list[tuple[str, str]]:
    """The ``(name, version)`` pairs from ``pip list --format=json``."""
    start = output.find("[")
    try:
        items = json.loads(output[start : output.rfind("]") + 1]) if start >= 0 else []
    except ValueError:
        return []
    return sorted(
        ((item["name"], item.get("version", "")) for item in items if normalize(item.get("name", "")) not in _BUILT_IN),
        key=lambda pair: pair[0].lower(),
    )


# -- requirements.txt ------------------------------------------------------------------


def read_requirements(project: Path) -> list[str]:
    """The package lines of ``requirements.txt`` (without comments)."""
    try:
        text = (project / REQUIREMENTS).read_text(encoding="utf-8")
    except OSError:
        return []
    lines = []
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped:
            lines.append(stripped)
    return lines


def record_requirement(project: Path, name: str, version: str) -> None:
    """Write ``name==version`` into ``requirements.txt``, replacing an older
    line for the same package and keeping everything else."""
    path = project / REQUIREMENTS
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = [
            "# Packages this project needs, one per line.",
            "# Python Canvas adds packages here when you install them.",
        ]
    entry = f"{name}=={version}" if version else name
    wanted = normalize(name)
    replaced = False
    for index, line in enumerate(lines):
        match = _NAME_AT_START.match(line)
        if match and not line.lstrip().startswith("#") and normalize(match.group(1)) == wanted:
            lines[index] = entry
            replaced = True
            break
    if not replaced:
        lines.append(entry)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
