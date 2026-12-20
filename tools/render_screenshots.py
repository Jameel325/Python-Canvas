"""Render screenshots of Python Canvas without showing a window.

Creates a sample project like the one in the design, runs real programs in
it and saves PNG pictures of the window:

    python tools/render_screenshots.py --out build/screenshots

Use the bundled Python for accurate pictures: run ``tools/fetch_runtime.py``
first, or point ``PYTHON_CANVAS_RUNTIME`` at a Python 3.15 folder.

The pictures of the package installer, Settings and AI hints use sample
answers instead of asking PyPI, GitHub or an AI, so no network is needed.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GAME = """# Guess the secret number in 3 tries
import random

secret = random.randint(1, 10)
tries = 3

print("Guess a number between 1 and 10")

while tries > 0:
    guess = int(input("> "))
    tries = tries - 1
    if guess == secret:
        print("You got it!")
        break
    elif guess < secret:
        print("Too low!")
    else:
        print("Too high!")
    print("You have " + tries + " tries left")
"""

_output_folder = Path("build/screenshots")

#: The same game before the last line was added; it finishes without errors.
GAME_WITHOUT_BUG = GAME.replace('    print("You have " + tries + " tries left")\n', "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path("build/screenshots"))
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    global _output_folder
    _output_folder = options.out

    from PySide6.QtCore import QEventLoop

    from python_canvas.app import create_application
    from python_canvas.settings import AppSettings
    from python_canvas.ui.main_window import MainWindow

    app = create_application([])
    workspace = Path(tempfile.mkdtemp(prefix="python-canvas-screens-"))

    def wait(condition, timeout: float = 120) -> None:
        end = time.monotonic() + timeout
        while not condition() and time.monotonic() < end:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            time.sleep(0.01)

    def settle() -> None:
        for _ in range(20):
            app.processEvents()
            time.sleep(0.01)

    def new_window() -> MainWindow:
        window = MainWindow(AppSettings(workspace / f"settings-{time.monotonic_ns()}.ini"))
        window.resize(1440, 900)
        window.show()
        wait(lambda: window.runs.info is not None or bool(window.runs.runtime_problem))
        return window

    def save(window: MainWindow, name: str) -> None:
        settle()
        path = options.out / name
        window.grab().save(str(path))
        print(f"Saved {path}")

    def play(window: MainWindow, answers: list[str]):
        view = window.run_current_file()
        for answer in answers:
            wait(lambda: view.input_bar.waiting or not window.runs.is_running)
            if not window.runs.is_running:
                break
            view.input_bar.field.setText(answer)
            view.input_bar._submit()
        wait(lambda: not window.runs.is_running)
        return view

    # 1. Welcome: no folder open yet.
    window = new_window()
    save(window, "01-welcome.png")
    window.close()

    # 2. The design: the guessing game's line 19 explained.
    project = workspace / "guessing-game"
    project.mkdir()
    (project / "helpers.py").write_text("def greet(name):\n    return f'Hello {name}'\n", encoding="utf-8")
    (project / "high_scores.txt").write_text("3\n", encoding="utf-8")
    (project / "main.py").write_text(GAME_WITHOUT_BUG, encoding="utf-8")
    window = new_window()
    window.open_folder(project)
    window.open_file(project / "main.py")
    for minutes_ago in (3, 1):
        view = play(window, ["5", "5", "5"])
        view.started = time.time() - minutes_ago * 60
    (project / "main.py").write_text(GAME, encoding="utf-8")
    window.editor_card.sync_with_disk()
    for _attempt in range(40):
        view = play(window, ["5"])
        if "Too low!" in view.transcript.plain_text():
            break
        window.output_card.remove_run(view)  # the secret was 5 or lower; try again
    window.output_card.refresh_times()
    save(window, "02-error-explained.png")

    # 3. A program waiting for input.
    (project / "main.py").write_text(GAME, encoding="utf-8")
    window.editor_card.sync_with_disk()
    view = window.run_current_file()
    wait(lambda: view.input_bar.waiting)
    view.input_bar.field.setText("7")
    save(window, "03-waiting-for-input.png")
    window.runs.stop()
    wait(lambda: not window.runs.is_running)

    # 4. A syntax error with a suggested fix.
    (project / "main.py").write_text(
        "tries = 3\n\nwhile tries > 0\n    print(tries)\n    tries = tries - 1\n", encoding="utf-8"
    )
    window.editor_card.sync_with_disk()
    play(window, [])
    save(window, "04-syntax-error.png")

    # 5. A file named like a module it imports.
    (project / "random.py").write_text("# My random helpers\n", encoding="utf-8")
    (project / "main.py").write_text(GAME, encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.file_card.refresh()
    play(window, [])
    save(window, "05-file-hides-module.png")
    (project / "random.py").unlink()
    window.file_card.refresh()
    window.editor_card.clear_error_marks()

    save_extra_pictures(window, project, wait, save, settle)
    window.close()
    return 0


def save_extra_pictures(window, project: Path, wait, save, settle) -> None:
    """The Terminal, the package installer, New project, Settings and AI hints."""
    from python_canvas.core import pypi, secrets, updates
    from python_canvas.core.ai import AiSettings
    from python_canvas.ui.new_project import NewProjectDialog
    from python_canvas.ui.output.output_card import TERMINAL_TAB
    from python_canvas.ui.settings_dialog import SettingsDialog

    def save_dialog(dialog, name: str) -> None:
        dialog.show()
        settle()
        path = Path(window_folder[0]) / name
        dialog.grab().save(str(path))
        print(f"Saved {path}")
        dialog.close()

    window_folder = [str(_output_folder)]

    # 6. The Terminal with the live >>> prompt.
    window.output_card.show_tab(TERMINAL_TAB)
    terminal = window.terminal
    for line in ["python --version", "pip list"]:
        terminal.run_line(line)
        wait(lambda: not terminal.busy)
    terminal.run_line("python")
    wait(lambda: terminal.transcript.plain_text().rstrip().endswith(">>>"))
    for line in ["word = 'canvas'", "word.upper()"]:
        terminal.run_line(line)
        settle()
    wait(lambda: "'CANVAS'" in terminal.transcript.plain_text())
    save(window, "06-terminal.png")
    terminal.run_line("exit()")
    wait(lambda: not terminal.busy)

    # 7. The package installer, showing what it would install.
    info = pypi.PackageInfo("requests", "2.32.3", "Python HTTP for Humans.", "https://pypi.org/project/requests/")
    dialog = window.open_packages()
    dialog.name_field.setText("requests")
    dialog._looked_up(info, None, False)
    report = (
        '{"install": [{"metadata": {"name": "requests", "version": "2.32.3"}}, '
        '{"metadata": {"name": "charset-normalizer", "version": "3.4.0"}}, '
        '{"metadata": {"name": "idna", "version": "3.10"}}, {"metadata": {"name": "urllib3", "version": "2.2.3"}}, '
        '{"metadata": {"name": "certifi", "version": "2024.8.30"}}]}'
    )
    dialog._previewed(0, report)
    save_dialog(dialog, "07-packages.png")

    # 8. New project.
    save_dialog(NewProjectDialog(window, project.parent), "08-new-project.png")

    # 9. Settings with AI hints turned on and an update found.
    secrets.store_available = lambda: True
    secrets.get_api_key = lambda provider: "sample"
    window.settings.ai = AiSettings(enabled=True)
    newer = updates.UpdateInfo("0.2.0", "0.3.0", "https://github.com/Jameel325/python-canvas/releases")
    dialog = SettingsDialog(window, window.settings, check_for_updates=lambda: newer)
    dialog._checked(newer, None)
    save_dialog(dialog, "09-settings.png")

    # 10. Asking the AI for a hint about the guessing game's error.
    (project / "main.py").write_text(GAME, encoding="utf-8")
    window.editor_card.sync_with_disk()
    window.output_card.show_tab(0)
    view = window.run_current_file()
    wait(lambda: view.input_bar.waiting or not window.runs.is_running)
    if window.runs.is_running:
        view.input_bar.field.setText("5")
        view.input_bar._submit()
    wait(lambda: not window.runs.is_running)
    window.ai_panel._ask = lambda settings, key, messages: (
        "Line 19 joins text with `tries`, but `tries` holds a number, and `+` can only join text to text.\n\n"
        "**What could you change so both sides of each `+` are text?**"
    )
    window.ask_ai(view)
    save(window, "10-ask-ai-preview.png")
    window.ai_panel.send()
    wait(lambda: window.ai_panel.answer.isVisible())
    save(window, "11-ai-hint.png")


if __name__ == "__main__":
    sys.exit(main())
