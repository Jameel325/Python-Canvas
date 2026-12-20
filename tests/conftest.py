"""Shared test setup.

Tests run Qt without a screen (the "offscreen" platform), so they work the
same on a laptop and on a CI server.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

SAMPLE_GAME = """# Guess the secret number in 3 tries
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


@pytest.fixture
def sample_game() -> str:
    """The guessing game from the design, which fails on line 19."""
    return SAMPLE_GAME


@pytest.fixture(scope="session", autouse=True)
def styled_app(qapp):
    """Give the test application the real fonts, palette and style sheet."""
    from python_canvas.app import create_application

    return create_application([])


@pytest.fixture
def settings(tmp_path):
    from python_canvas.settings import AppSettings

    return AppSettings(tmp_path / "settings" / "settings.ini")


@pytest.fixture
def project(tmp_path) -> Path:
    """A small project folder like the one in the design."""
    folder = tmp_path / "guessing-game"
    folder.mkdir()
    (folder / "main.py").write_text(SAMPLE_GAME, encoding="utf-8")
    (folder / "helpers.py").write_text("def greet(name):\n    return 'Hello ' + name\n", encoding="utf-8")
    (folder / "high_scores.txt").write_text("3\n", encoding="utf-8")
    return folder


@pytest.fixture
def window(qtbot, settings):
    """A main window that skips real dialogs and never touches the real trash."""
    from python_canvas.ui.main_window import MainWindow

    main_window = MainWindow(settings)
    qtbot.addWidget(main_window)
    main_window.resize(1440, 900)
    main_window.show()
    qtbot.waitExposed(main_window)
    yield main_window
    main_window.close()


IS_WINDOWS = sys.platform == "win32"


@pytest.fixture(scope="session")
def runtime():
    """The Python used for learners' code in tests: PYTHON_CANVAS_RUNTIME if
    set (CI uses Python 3.15 this way), otherwise the Python running the tests."""
    from python_canvas.core.runtime import find_runtime

    return find_runtime()


@pytest.fixture(scope="session")
def runtime_info(runtime):
    from python_canvas.core.runtime import probe_runtime

    return probe_runtime(runtime)
