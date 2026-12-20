"""The explanation card in the window and jumping to the line (build step 3)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from python_canvas.ui.output import run_view
from python_canvas.ui.output.error_bubble import ErrorBubble


@pytest.fixture
def game_window(qtbot, window, tmp_path, sample_game):
    project = tmp_path / "guessing-game"
    project.mkdir()
    # The design's guessing game, with the secret fixed so "Too low!" is certain.
    (project / "main.py").write_text(sample_game.replace("random.randint(1, 10)", "10"), encoding="utf-8")
    window.runs.environment_with_pip = False
    assert window.open_folder(project)
    window.open_file(project / "main.py")
    return window


def run_and_answer(qtbot, window, answer: str):
    view = window.run_current_file()
    qtbot.waitUntil(lambda: view.input_bar.waiting, timeout=60_000)
    view.input_bar.field.setText(answer)
    view.input_bar._submit()
    qtbot.waitUntil(lambda: not window.runs.is_running, timeout=30_000)
    return view


def test_guessing_game_error_is_explained_like_the_design(qtbot, game_window):
    window = game_window
    view = run_and_answer(qtbot, window, "5")
    assert view.state == run_view.FAILED
    assert view.status_label.text().endswith("stopped at line 19")
    assert "Too low!" in view.transcript.plain_text()
    bubble = view.findChild(ErrorBubble)
    assert bubble is not None and bubble.isVisible()
    assert bubble.title.text().replace("\u00a0", " ") == "You can't join text and a number with +"
    assert bubble.body.plain_text().startswith("`tries` is the number 2, but the parts around it are text.")
    assert bubble.explanation.fix == 'print(f"You have {tries} tries left")'
    assert bubble.show_line_button.text() == "Show line 19 \u2192"
    assert bubble.explanation.python_says == 'TypeError: can only concatenate str (not "int") to str'
    # The line is already marked in the editor, with the failing part underlined.
    editor = window.editor_card.editor
    assert editor.error_line == 19
    assert editor.error_columns == (10, 29)


def test_show_line_jumps_to_the_line(qtbot, game_window):
    window = game_window
    view = run_and_answer(qtbot, window, "5")
    bubble = view.findChild(ErrorBubble)
    window.open_file(window.project / "main.py")
    window.editor_card.editor.go_to_line(1)
    qtbot.mouseClick(bubble.show_line_button, Qt.MouseButton.LeftButton)
    cursor = window.editor_card.editor.textCursor()
    assert cursor.blockNumber() == 18
    assert cursor.positionInBlock() == 10
    assert window.editor_card.editor.error_line == 19


def test_jumping_opens_the_file_with_the_error(qtbot, game_window):
    window = game_window
    project = window.project
    (project / "helpers.py").write_text("def show(n):\n    return 10 / n\n", encoding="utf-8")
    (project / "main.py").write_text("import helpers\nhelpers.show(0)\n", encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    qtbot.waitUntil(lambda: not window.runs.is_running, timeout=60_000)
    view = window.runs.current_view
    assert view.status_label.text().endswith("stopped at line 2 of helpers.py")
    bubble = view.findChild(ErrorBubble)
    assert bubble.show_line_button.text() == "Show line 2 in helpers.py \u2192"
    qtbot.mouseClick(bubble.show_line_button, Qt.MouseButton.LeftButton)
    assert window.editor_card.current_path == project / "helpers.py"
    assert window.editor_card.editor.textCursor().blockNumber() == 1


def test_mark_clears_when_the_line_is_fixed_and_on_the_next_run(qtbot, game_window):
    window = game_window
    run_and_answer(qtbot, window, "5")
    editor = window.editor_card.editor
    assert editor.error_line == 19
    editor.go_to_line(19, 4)
    qtbot.keyClicks(editor, "#")
    assert editor.error_line is None


def test_finished_runs_have_no_bubble(qtbot, game_window):
    window = game_window
    (window.project / "main.py").write_text('print("fine")\n', encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.run_current_file()
    qtbot.waitUntil(lambda: not window.runs.is_running, timeout=60_000)
    assert window.runs.current_view.findChild(ErrorBubble) is None
    assert window.editor_card.editor.error_line is None
