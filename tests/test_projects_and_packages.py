"""Starter templates, the package installer and requirements.txt (build step 4)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import urllib.error
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from python_canvas.core import packages, pypi
from python_canvas.core.files import FileOperationError
from python_canvas.core.runner import ProgramRunner
from python_canvas.core.runtime import clean_environment
from python_canvas.core.templates import BLANK, SMALL_PACKAGE, TEMPLATES, TEXT_GAME, create_project
from python_canvas.ui.output.error_bubble import ErrorBubble

# -- Templates ------------------------------------------------------------------------


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda template: template.key)
def test_every_template_runs_straight_away(qtbot, tmp_path, runtime, template):
    project = create_project(tmp_path, "demo", template)
    assert (project / template.main).is_file()
    runner = ProgramRunner()
    output: list[str] = []
    runner.output.connect(lambda text, _stream: output.append(text))
    runner.input_requested.connect(lambda _prompt: runner.send_input("10"))
    with qtbot.waitSignal(runner.finished, timeout=30_000) as blocker:
        runner.start(runtime.executable, project / template.main, project, clean_environment())
    result = blocker.args[0]
    assert result.exit_code == 0, result.stderr
    assert "".join(output).strip()


def test_template_contents():
    assert set(SMALL_PACKAGE.files) == {"main.py", "greetings/__init__.py", "greetings/messages.py", "requirements.txt"}
    assert "input(" in TEXT_GAME.files["main.py"] and "random" in TEXT_GAME.files["main.py"]
    assert BLANK.files == {"main.py": BLANK.files["main.py"]}


def test_projects_need_a_good_name_and_a_free_folder(tmp_path):
    with pytest.raises(FileOperationError, match="can't contain"):
        create_project(tmp_path, "my/game", BLANK)
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "notes.txt").write_text("keep me")
    with pytest.raises(FileOperationError, match="already a folder"):
        create_project(tmp_path, "taken", BLANK)
    assert (tmp_path / "taken" / "notes.txt").read_text() == "keep me"


def test_new_project_from_the_window(window, tmp_path):
    window.ask_new_project = lambda *_args: (TEXT_GAME, tmp_path, "number-game")
    folder = window.new_project()
    assert folder == tmp_path / "number-game"
    assert window.project == folder.resolve()
    assert window.editor_card.current_path == folder.resolve() / "main.py"
    assert window.settings.project_location == tmp_path


# -- requirements.txt and pip output --------------------------------------------------


def test_requirements_are_recorded_and_updated(tmp_path):
    packages.record_requirement(tmp_path, "requests", "2.32.3")
    assert packages.read_requirements(tmp_path) == ["requests==2.32.3"]
    text = (tmp_path / "requirements.txt").read_text()
    assert text.startswith("# Packages this project needs")
    packages.record_requirement(tmp_path, "Requests", "2.33.0")
    packages.record_requirement(tmp_path, "pygame-ce", "2.5.2")
    assert packages.read_requirements(tmp_path) == ["Requests==2.33.0", "pygame-ce==2.5.2"]


def test_pip_reports_are_read():
    preview = (
        'some log line\n{"version": "1", "install": [{"metadata": {"name": "requests", "version": "2.32.3"}},'
        ' {"metadata": {"name": "idna", "version": "3.10"}}]}'
    )
    assert packages.parse_preview(preview) == [("requests", "2.32.3"), ("idna", "3.10")]
    listed = json.dumps([{"name": "pip", "version": "26.0"}, {"name": "Requests", "version": "2.32.3"}])
    assert packages.parse_installed(listed) == [("Requests", "2.32.3")]
    assert packages.normalize("Py_Game.CE") == "py-game-ce"
    assert packages.is_valid_name("pygame-ce") and not packages.is_valid_name("rm -rf /")


# -- PyPI -------------------------------------------------------------------------------


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def test_pypi_lookup_reads_the_answer():
    seen = []

    def opener(request, timeout):
        seen.append(request.full_url)
        body = {"info": {"name": "requests", "version": "2.32.3", "summary": "HTTP for Humans."}}
        return FakeResponse(json.dumps(body).encode())

    info = pypi.lookup("Requests", opener=opener)
    assert info == pypi.PackageInfo("requests", "2.32.3", "HTTP for Humans.", "https://pypi.org/project/requests/")
    assert seen == ["https://pypi.org/pypi/requests/json"]


def test_pypi_lookup_explains_problems():
    def missing(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

    def offline(request, timeout):
        raise urllib.error.URLError("no network")

    with pytest.raises(pypi.PackageNotFound, match="no package called"):
        pypi.lookup("not-a-real-package", opener=missing)
    with pytest.raises(pypi.PackageLookupError, match="internet connection"):
        pypi.lookup("requests", opener=offline)


# -- Installing (offline, from a package built here) ------------------------------------


def make_wheel(folder: Path, name: str = "canvas_demo", version: str = "1.0") -> Path:
    """Build a tiny, valid wheel so pip can install without the internet."""
    dist_info = f"{name}-{version}.dist-info"
    files = {
        f"{name}/__init__.py": "VALUE = 42\n",
        f"{dist_info}/METADATA": f"Metadata-Version: 2.1\nName: {name.replace('_', '-')}\nVersion: {version}\n",
        f"{dist_info}/WHEEL": "Wheel-Version: 1.0\nGenerator: tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    records = []
    for path, text in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=").decode()
        records.append(f"{path},sha256={digest},{len(text.encode())}")
    records.append(f"{dist_info}/RECORD,,")
    wheel = folder / f"{name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for path, text in files.items():
            archive.writestr(path, text)
        archive.writestr(f"{dist_info}/RECORD", "\n".join(records) + "\n")
    return wheel


def test_install_previews_installs_and_records(qtbot, window, tmp_path, monkeypatch):
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    make_wheel(wheels)
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("PIP_FIND_LINKS", str(wheels))
    project = tmp_path / "shop"
    project.mkdir()
    (project / "main.py").write_text("import canvas_demo\nprint(canvas_demo.VALUE)\n")
    window.open_folder(project)
    info = pypi.PackageInfo("canvas-demo", "1.0", "A demo package.", "https://pypi.org/project/canvas-demo/")
    monkeypatch.setattr(pypi, "lookup", lambda name: info)

    dialog = window.open_packages()
    qtbot.addWidget(dialog)
    dialog.name_field.setText("canvas-demo")
    dialog.look_up()
    qtbot.waitUntil(lambda: dialog.card.isVisible(), timeout=10_000)
    assert dialog.card_title.text() == "canvas-demo  1.0"
    assert dialog.card_warning.isVisible()  # not one of the well-known packages
    qtbot.mouseClick(dialog.install_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog.preview_label.isVisible(), timeout=240_000)
    assert dialog.preview_label.text() == "Python Canvas will install: canvas-demo 1.0"
    assert not (project / "requirements.txt").exists()  # nothing installed yet
    qtbot.mouseClick(dialog.install_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: "Installed canvas-demo" in dialog.status.text(), timeout=120_000)
    assert packages.read_requirements(project) == ["canvas-demo==1.0"]
    qtbot.waitUntil(lambda: "canvas-demo 1.0" in dialog.installed.text(), timeout=60_000)
    dialog.close()


def test_missing_well_known_package_offers_to_install_it(qtbot, window, tmp_path, monkeypatch):
    project = tmp_path / "game"
    project.mkdir()
    (project / "main.py").write_text("import pygame\n")
    window.runs.environment_with_pip = False
    window.open_folder(project)
    window.open_file(project / "main.py")
    window.run_current_file()
    qtbot.waitUntil(lambda: not window.runs.is_running, timeout=60_000)
    bubble = window.runs.current_view.findChild(ErrorBubble)
    assert bubble.install_button is not None and bubble.install_button.text() == "Install pygame-ce"
    opened = []
    monkeypatch.setattr(window, "open_packages", lambda package=None: opened.append(package))
    window.runs.install_requested.disconnect()
    window.runs.install_requested.connect(window.open_packages)
    qtbot.mouseClick(bubble.install_button, Qt.MouseButton.LeftButton)
    assert opened == ["pygame-ce"]
