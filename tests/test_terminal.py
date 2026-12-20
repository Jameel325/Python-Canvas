"""The Terminal tab: commands first, then the live >>> prompt (build step 4)."""

from __future__ import annotations

import pytest

from python_canvas.ui.output.output_card import TERMINAL_TAB


@pytest.fixture
def terminal(qtbot, window, tmp_path):
    project = tmp_path / "playground"
    (project / "data").mkdir(parents=True)
    window.runs.environment_with_pip = False
    window.open_folder(project)
    window.output_card.show_tab(TERMINAL_TAB)
    return window.terminal


def wait_idle(qtbot, terminal, timeout=120_000):
    qtbot.waitUntil(lambda: not terminal.busy, timeout=timeout)


def text_of(terminal) -> str:
    return terminal.transcript.plain_text()


def test_python_means_the_projects_own_python(qtbot, terminal, runtime_info):
    terminal.run_line("python --version")
    wait_idle(qtbot, terminal)
    assert f"Python {runtime_info.short_version}" in text_of(terminal)
    terminal.run_line('python -c "import sys; print(sys.prefix)"')
    wait_idle(qtbot, terminal)
    assert ".venv" in text_of(terminal)


def test_live_python_prompt(qtbot, terminal):
    terminal.run_line("python")
    qtbot.waitUntil(lambda: text_of(terminal).rstrip().endswith(">>>"), timeout=120_000)
    assert terminal.command is not None
    assert 'Type "help"' in text_of(terminal)  # Python's own welcome line
    assert "exit()" in terminal.field.placeholderText()
    terminal.run_line("answer = 21 * 2")
    terminal.run_line("print(answer)")
    qtbot.waitUntil(lambda: "42" in text_of(terminal), timeout=10_000)
    terminal.run_line("exit()")
    wait_idle(qtbot, terminal, timeout=10_000)
    assert terminal.field.placeholderText().startswith("Type a command")


def test_cd_clear_and_history(qtbot, terminal):
    terminal.run_line("cd data")
    assert terminal.folder.name == "data"
    assert terminal.prompt.text() == "playground/data \u203a"
    terminal.run_line("cd nowhere")
    assert "no folder called nowhere" in text_of(terminal)
    terminal.run_line("cd")
    assert terminal.folder == terminal.project
    terminal.run_line("clear")
    assert text_of(terminal) == ""
    assert terminal.history == ["cd data", "cd nowhere", "cd", "clear"]


def test_stop_ends_a_running_command(qtbot, terminal):
    terminal.run_line('python -c "import time; time.sleep(60)"')
    qtbot.waitUntil(lambda: terminal.command is not None and terminal.command.is_running(), timeout=120_000)
    terminal.stop()
    wait_idle(qtbot, terminal, timeout=5_000)
    assert text_of(terminal).endswith("Stopped")


def test_changing_project_resets_the_terminal(qtbot, window, terminal, tmp_path):
    terminal.run_line("cd data")
    other = tmp_path / "other"
    other.mkdir()
    window.open_folder(other)
    assert terminal.project == other.resolve()
    assert terminal.folder == other.resolve()
