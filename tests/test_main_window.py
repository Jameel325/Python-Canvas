"""The window as a whole: folders, files and automatic saving (build step 1)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt

from python_canvas.core import files as files_module
from python_canvas.ui.main_window import MainWindow


def open_project(window: MainWindow, folder: Path) -> None:
    assert window.open_folder(folder)


def listed_names(window: MainWindow) -> list[str]:
    return [path.name for path in window.file_card.model.all_paths()]


def test_window_starts_with_the_open_folder_prompt(window):
    assert window.editor_card.visible_page() == "no-folder"
    assert not window.editor_card.run_button.isEnabled()
    assert not window.editor_card.stop_button.isEnabled()


def test_opening_a_folder_lists_files_but_hides_housekeeping(window, project):
    (project / ".venv").mkdir()
    (project / "__pycache__").mkdir()
    (project / "data").mkdir()
    open_project(window, project)
    assert listed_names(window) == ["data", "helpers.py", "high_scores.txt", "main.py"]
    assert window.header.chip.text() == "guessing-game"
    assert "guessing-game" in window.windowTitle()
    assert window.editor_card.visible_page() == "no-file"


def test_create_type_and_find_the_text_after_reopening(qtbot, window, project, settings):
    """The step 1 check: create hello.py, type in it, close and reopen the app."""
    open_project(window, project)
    window.file_card.ask_name = lambda *args, **kwargs: "hello"
    created = window.file_card.new_file()
    assert created == project / "hello.py"
    assert window.editor_card.current_path == created
    assert "hello.py" in listed_names(window)

    window.editor_card.editor.setFocus()
    qtbot.keyClicks(window.editor_card.editor, 'print("hi")')
    # Saved automatically shortly after typing stops, without pressing Save.
    qtbot.waitUntil(lambda: created.read_text(encoding="utf-8") == 'print("hi")', timeout=3000)
    qtbot.waitUntil(lambda: window.editor_card.save_status.state == "saved", timeout=3000)
    window.close()

    reopened = MainWindow(settings)
    qtbot.addWidget(reopened)
    reopened.show()
    reopened.restore_session()
    assert reopened.project == project.resolve()
    assert reopened.editor_card.current_path == created.resolve()
    assert reopened.editor_card.editor.toPlainText() == 'print("hi")'
    reopened.close()


def test_switching_files_saves_immediately(qtbot, window, project):
    open_project(window, project)
    window.open_file(project / "helpers.py")
    qtbot.keyClicks(window.editor_card.editor, "# edited")
    qtbot.keyClick(window.editor_card.editor, Qt.Key.Key_Return)
    window.open_file(project / "main.py")
    assert (project / "helpers.py").read_text(encoding="utf-8").startswith("# edited")


def test_ctrl_s_saves_right_away(qtbot, window, project):
    open_project(window, project)
    window.open_file(project / "helpers.py")
    qtbot.keyClicks(window.editor_card.editor, "# now")
    qtbot.keyClick(window.editor_card.editor, Qt.Key.Key_Return)
    qtbot.keyClick(window.editor_card.editor, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert (project / "helpers.py").read_text(encoding="utf-8").startswith("# now")


def test_rename_keeps_the_file_open(window, project):
    open_project(window, project)
    window.open_file(project / "helpers.py")
    window.file_card.ask_name = lambda *args, **kwargs: "tools.py"
    new_path = window.file_card.rename_path(project / "helpers.py")
    assert new_path == project / "tools.py"
    assert window.editor_card.current_path == new_path
    assert window.editor_card.file_pill.name() == "tools.py"
    assert "tools.py" in listed_names(window) and "helpers.py" not in listed_names(window)


def test_delete_moves_to_trash_and_closes_the_file(monkeypatch, window, project):
    open_project(window, project)
    window.open_file(project / "helpers.py")
    trashed = []

    def fake_trash(path, trash=None):
        trashed.append(path)
        path.unlink()

    monkeypatch.setattr(files_module, "move_to_trash", fake_trash)
    window.file_card.confirm = lambda *args, **kwargs: True
    assert window.file_card.delete_path(project / "helpers.py")
    assert trashed == [project / "helpers.py"]
    assert window.editor_card.current_path is None
    assert "helpers.py" not in listed_names(window)


def test_cancelled_delete_changes_nothing(window, project):
    open_project(window, project)
    window.file_card.confirm = lambda *args, **kwargs: False
    assert not window.file_card.delete_path(project / "main.py")
    assert (project / "main.py").exists()


def test_files_made_by_programs_appear_and_open_files_reload(window, project):
    open_project(window, project)
    window.open_file(project / "high_scores.txt")
    (project / "new_data.csv").write_text("a,b\n", encoding="utf-8")
    (project / "high_scores.txt").write_text("3\n5\n", encoding="utf-8")
    window.file_card.refresh()
    window.editor_card.sync_with_disk()
    assert "new_data.csv" in listed_names(window)
    assert window.editor_card.editor.toPlainText() == "3\n5\n"


def test_folders_open_and_new_files_go_inside_the_selected_folder(window, project):
    (project / "data").mkdir()
    (project / "data" / "levels.txt").write_text("1\n", encoding="utf-8")
    open_project(window, project)
    index = window.file_card.model.index_for_path(project / "data")
    window.file_card.view.setCurrentIndex(index)
    window.file_card.view.toggle(index)
    assert window.file_card.view.isExpanded(index)
    assert project / "data" / "levels.txt" in window.file_card.model.all_paths()
    window.file_card.ask_name = lambda *args, **kwargs: "level2.txt"
    created = window.file_card.new_file()
    assert created == project / "data" / "level2.txt"


def test_pictures_show_a_friendly_message(window, project):
    (project / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    open_project(window, project)
    assert not window.open_file(project / "logo.png")
    assert window.editor_card.visible_page() == "message"
    assert not window.editor_card.run_button.isEnabled()


def test_run_button_is_only_enabled_for_python_files(window, project):
    open_project(window, project)
    window.open_file(project / "high_scores.txt")
    assert not window.editor_card.run_button.isEnabled()
    window.open_file(project / "main.py")
    assert window.editor_card.run_button.isEnabled()
