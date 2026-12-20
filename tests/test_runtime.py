"""Finding the runtime and keeping other Pythons out (no windows involved)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from python_canvas.core import runtime as runtime_module
from python_canvas.core.runtime import (
    RUNTIME_ENV_VAR,
    RuntimeNotFoundError,
    clean_environment,
    find_runtime,
    interpreter_in,
    probe_runtime,
)

EXECUTABLE = "python.exe" if sys.platform == "win32" else "bin/python3"


def fake_runtime(folder: Path, nested: bool = False) -> Path:
    """A folder laid out like a python-build-standalone download."""
    base = folder / "python" if nested else folder
    executable = base / EXECUTABLE
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_text("")
    return executable


def test_override_can_point_to_a_folder_or_an_executable(tmp_path):
    executable = fake_runtime(tmp_path / "runtime")
    assert find_runtime({RUNTIME_ENV_VAR: str(tmp_path / "runtime")}, tmp_path).executable == executable
    found = find_runtime({RUNTIME_ENV_VAR: str(executable)}, tmp_path)
    assert found.executable == executable and found.source == "override"


def test_bad_override_is_an_error_not_a_silent_fallback(tmp_path):
    with pytest.raises(RuntimeNotFoundError, match=RUNTIME_ENV_VAR):
        find_runtime({RUNTIME_ENV_VAR: str(tmp_path / "nothing-here")}, tmp_path)


def test_runtime_folder_next_to_the_app_is_used(tmp_path):
    executable = fake_runtime(tmp_path / "runtime", nested=True)
    found = find_runtime({}, tmp_path)
    assert found.executable == executable and found.source == "bundled"


def test_without_a_runtime_folder_the_apps_own_python_is_used_from_source(tmp_path):
    found = find_runtime({}, tmp_path)
    assert found.source == "app"
    assert found.executable == Path(sys.executable).absolute()


def test_packaged_app_without_runtime_reports_a_clear_problem(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime_module, "is_frozen", lambda: True)
    with pytest.raises(RuntimeNotFoundError, match="Reinstalling"):
        find_runtime({}, tmp_path)


def test_path_is_never_searched(tmp_path, monkeypatch):
    # Even with a "python" on PATH, an empty app folder falls back to the
    # Python running the app, never to PATH.
    fake_runtime(tmp_path / "elsewhere")
    monkeypatch.setenv("PATH", str(tmp_path / "elsewhere" / "bin"))
    assert find_runtime({}, tmp_path / "app").executable == Path(sys.executable).absolute()


def test_interpreter_in_accepts_both_layouts(tmp_path):
    flat = fake_runtime(tmp_path / "flat")
    nested = fake_runtime(tmp_path / "nested", nested=True)
    assert interpreter_in(tmp_path / "flat") == flat
    assert interpreter_in(tmp_path / "nested") == nested
    assert interpreter_in(tmp_path / "missing") is None


def test_clean_environment_removes_other_pythons_settings():
    environment = clean_environment(
        {"PATH": "/bin", "PYTHONHOME": "/other", "PYTHONPATH": "/other/lib", "VIRTUAL_ENV": "/x", "HOME": "/h"}
    )
    assert "PYTHONHOME" not in environment and "PYTHONPATH" not in environment
    assert "VIRTUAL_ENV" not in environment
    assert environment["PATH"] == "/bin" and environment["HOME"] == "/h"
    assert environment["PYTHONUNBUFFERED"] == "1"
    assert environment["PYTHONIOENCODING"] == "utf-8"


def test_probe_reports_version_and_base_interpreter(runtime):
    info = probe_runtime(runtime)
    assert info.version[0] == 3 and info.version[1] >= 11
    assert info.base_executable.exists()
    assert info.short_version == f"{info.version[0]}.{info.version[1]}"


def test_probe_of_a_broken_runtime_explains_the_problem(tmp_path):
    broken = runtime_module.Runtime(fake_runtime(tmp_path / "broken"), "override")
    with pytest.raises(RuntimeNotFoundError, match="didn't start"):
        probe_runtime(broken)
