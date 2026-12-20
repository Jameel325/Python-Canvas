"""Each project's own environment (``.venv``)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from python_canvas.core.environment import BROKEN, FOREIGN, MISSING, READY, ProjectEnvironment
from python_canvas.core.preparation import EnvironmentBuilder
from python_canvas.core.runtime import RuntimeInfo, clean_environment


def build(qtbot, environment: ProjectEnvironment, with_pip: bool) -> tuple[bool, str]:
    builder = EnvironmentBuilder(environment, with_pip=with_pip)
    with qtbot.waitSignal(builder.finished, timeout=240_000) as blocker:
        builder.start()
    return tuple(blocker.args)


def test_new_project_has_no_environment(tmp_path, runtime, runtime_info):
    assert ProjectEnvironment(tmp_path, runtime, runtime_info).status().state == MISSING


def test_environment_is_created_and_recognised(qtbot, tmp_path, runtime, runtime_info):
    environment = ProjectEnvironment(tmp_path, runtime, runtime_info)
    success, problem = build(qtbot, environment, with_pip=False)
    assert success, problem
    assert environment.status().state == READY
    assert (tmp_path / ".venv" / "pyvenv.cfg").is_file()
    # The environment's Python runs, and is a different interpreter prefix
    # from the runtime itself.
    output = subprocess.run(
        [str(environment.python), "-c", "import sys; print(sys.prefix)"],
        capture_output=True,
        text=True,
        env=clean_environment(),
        check=True,
    ).stdout.strip()
    assert Path(output).resolve() == environment.path.resolve()


def test_environment_with_pip(qtbot, tmp_path, runtime, runtime_info):
    """The full setup that real projects get, including pip for installing
    packages later. Slower, so only done once."""
    environment = ProjectEnvironment(tmp_path, runtime, runtime_info)
    success, problem = build(qtbot, environment, with_pip=True)
    assert success, problem
    completed = subprocess.run(
        [str(environment.python), "-m", "pip", "--version"],
        capture_output=True,
        text=True,
        env=clean_environment(),
    )
    assert completed.returncode == 0, completed.stderr
    assert str(environment.path) in completed.stdout or ".venv" in completed.stdout


def test_environment_from_another_python_is_recognised(tmp_path, runtime, runtime_info):
    venv = tmp_path / ".venv"
    python = ProjectEnvironment(tmp_path, runtime, runtime_info).python
    python.parent.mkdir(parents=True)
    python.write_text("")
    (venv / "pyvenv.cfg").write_text("home = /some/other/python\nversion = 3.12.1\n")
    status = ProjectEnvironment(tmp_path, runtime, runtime_info).status()
    assert status.state == FOREIGN
    assert "different Python" in status.detail


def test_environment_for_another_version_is_recognised(tmp_path, runtime, runtime_info):
    venv = tmp_path / ".venv"
    python = ProjectEnvironment(tmp_path, runtime, runtime_info).python
    python.parent.mkdir(parents=True)
    python.write_text("")
    home = runtime_info.base_executable.parent
    (venv / "pyvenv.cfg").write_text(f"home = {home}\nversion = 2.7.18\n")
    status = ProjectEnvironment(tmp_path, runtime, runtime_info).status()
    assert status.state == FOREIGN
    assert "2.7.18" in status.detail


def test_incomplete_environment_is_broken(tmp_path, runtime, runtime_info):
    (tmp_path / ".venv").mkdir()
    assert ProjectEnvironment(tmp_path, runtime, runtime_info).status().state == BROKEN


def test_activated_environment_puts_the_project_python_first(tmp_path, runtime, runtime_info):
    environment = ProjectEnvironment(tmp_path, runtime, runtime_info)
    activated = environment.activated_environment({"PATH": os.pathsep.join(["/usr/bin", "/bin"])})
    first = activated["PATH"].split(os.pathsep)[0]
    assert Path(first) == environment.scripts_folder
    assert activated["VIRTUAL_ENV"] == str(environment.path)


def test_python_location_matches_the_platform(tmp_path, runtime):
    info = RuntimeInfo((3, 15, 0), Path(sys.executable))
    python = ProjectEnvironment(tmp_path, runtime, info).python
    if sys.platform == "win32":
        assert python.parts[-2:] == ("Scripts", "python.exe")
    else:
        assert python.parts[-2:] == ("bin", "python")
