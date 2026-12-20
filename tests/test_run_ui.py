"""Running code from the window: Run, F5, input, Stop and run history."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from python_canvas.core.environment import READY
from python_canvas.ui.output import run_view
from python_canvas.ui.output.transcript import Transcript


@pytest.fixture
def ready_window(qtbot, window, tmp_path):
    """A window with a project open and fast environment creation."""
    project = tmp_path / "hello-project"
    project.mkdir()
    (project / "main.py").write_text('print("hi")\n', encoding="utf-8")
    window.runs.environment_with_pip = False
    assert window.open_folder(project)
    window.open_file(project / "main.py")
    return window


def wait_for_end(qtbot, window, timeout=60_000):
    qtbot.waitUntil(lambda: window.runs.current_view is not None and not window.runs.is_running, timeout=timeout)
    return window.runs.current_view


def test_print_hi_shows_up_and_creates_the_project_environment(qtbot, ready_window):
    window = ready_window
    qtbot.mouseClick(window.editor_card.run_button, Qt.MouseButton.LeftButton)
    view = wait_for_end(qtbot, window)
    assert view.state == run_view.FINISHED
    assert "hi" in view.transcript.plain_text()
    assert "Setting up this project" in view.transcript.plain_text()
    assert (window.project / ".venv" / "pyvenv.cfg").is_file()
    assert window.output_card.version_label.text().startswith("Python 3.")


def test_second_run_reuses_the_environment_and_collapses_the_first(qtbot, ready_window):
    window = ready_window
    window.run_current_file()
    first = wait_for_end(qtbot, window)
    window.run_current_file()
    second = wait_for_end(qtbot, window)
    assert second.number == 2
    assert "Setting up" not in second.transcript.plain_text()
    assert second.transcript.plain_text() == "hi"
    rows = window.output_card.history_rows()
    assert [row.view for row in rows] == [first]
    # Clicking an earlier run opens it again.
    qtbot.mouseClick(rows[0], Qt.MouseButton.LeftButton)
    assert window.output_card.current is first


def test_f5_runs_and_unsaved_typing_is_saved_first(qtbot, ready_window):
    window = ready_window
    editor = window.editor_card.editor
    editor.selectAll()
    qtbot.keyClicks(editor, 'print("typed just now")')
    qtbot.keyClick(editor, Qt.Key.Key_F5)
    view = wait_for_end(qtbot, window)
    assert view.transcript.plain_text().endswith("All set.\ntyped just now")


def test_input_through_the_input_box(qtbot, ready_window):
    window = ready_window
    (window.project / "main.py").write_text('name = input("Name? ")\nprint("Hello, " + name)\n', encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    view = window.runs.current_view
    qtbot.waitUntil(lambda: view.input_bar.waiting, timeout=60_000)
    assert view.input_bar.isVisible()
    qtbot.keyClicks(view.input_bar.field, "Sam")
    qtbot.keyClick(view.input_bar.field, Qt.Key.Key_Return)
    wait_for_end(qtbot, window)
    assert view.transcript.plain_text().endswith("All set.\nName? Sam\nHello, Sam")
    assert view.state == run_view.FINISHED


def test_stop_button_ends_an_endless_loop_calmly(qtbot, ready_window):
    window = ready_window
    (window.project / "main.py").write_text("while True:\n    pass\n", encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    qtbot.waitUntil(lambda: window.runs.runner is not None and window.runs.runner.is_running(), timeout=60_000)
    assert window.editor_card.stop_button.isEnabled()
    qtbot.mouseClick(window.editor_card.stop_button, Qt.MouseButton.LeftButton)
    view = wait_for_end(qtbot, window, timeout=3_000)
    assert view.state == run_view.STOPPED
    assert view.transcript.plain_text().endswith("Program stopped")
    assert not window.editor_card.stop_button.isEnabled()


def test_run_while_running_restarts(qtbot, ready_window):
    window = ready_window
    (window.project / "main.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    first = window.runs.current_view
    qtbot.waitUntil(lambda: window.runs.runner is not None and window.runs.runner.is_running(), timeout=60_000)
    window.run_current_file()
    second = window.runs.current_view
    assert second is not first
    qtbot.waitUntil(lambda: first.state == run_view.STOPPED, timeout=5_000)
    window.runs.stop()
    wait_for_end(qtbot, window)


def test_files_written_by_the_program_appear(qtbot, ready_window):
    window = ready_window
    (window.project / "main.py").write_text('open("scores.txt", "w").write("10")\n', encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    wait_for_end(qtbot, window)
    names = [path.name for path in window.file_card.model.all_paths()]
    assert "scores.txt" in names and ".venv" not in names


def test_foreign_environment_is_only_replaced_after_asking(qtbot, ready_window, monkeypatch):
    window = ready_window
    venv = window.project / ".venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("home = /another/python\nversion = 3.12.0\n")
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    python.parent.mkdir(parents=True)
    python.write_text("")
    trashed: list[Path] = []

    def fake_trash(path, trash=None):
        import shutil

        trashed.append(path)
        shutil.rmtree(path)

    from python_canvas.core import files

    monkeypatch.setattr(files, "move_to_trash", fake_trash)
    window.runs.confirm = lambda *args, **kwargs: False
    window.run_current_file()
    view = wait_for_end(qtbot, window)
    assert view.state == run_view.CANCELLED and not trashed
    window.runs.confirm = lambda *args, **kwargs: True
    window.run_current_file()
    view = wait_for_end(qtbot, window)
    assert trashed == [venv]
    assert view.state == run_view.FINISHED
    from python_canvas.core.environment import ProjectEnvironment

    assert ProjectEnvironment(window.project, window.runs.runtime, window.runs.info).status().state == READY


def test_transcript_keeps_progress_counters_on_one_line(qtbot):
    transcript = Transcript()
    qtbot.addWidget(transcript)
    transcript.append("Loading 10%")
    transcript.append("\rLoading 50%")
    transcript.append("\rLoading 100%\nDone\n")
    assert transcript.plain_text() == "Loading 100%\nDone"
    transcript.append_note("Program stopped")
    assert transcript.plain_text() == "Loading 100%\nDone\nProgram stopped"
