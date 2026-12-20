"""The Terminal tab: type commands with this project's own Python switched on.

Commands run in the system's normal shell (Command Prompt on Windows), with
the project's environment active, so ``python`` and ``pip`` always mean the
project's own, even on a computer with another Python installed.

Typing ``python`` on its own opens Python's live ``>>>`` prompt. While any
command runs, lines typed into the box go to it, so programs that ask
questions work too. A few commands are handled by the Terminal itself:
``cd`` (change folder), ``clear`` or ``cls`` (clear the screen).
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from python_canvas.core.commands import Command
from python_canvas.core.runtime import clean_environment
from python_canvas.theme import Colors, code_font, ui_font
from python_canvas.ui.output.transcript import ERROR, OUTPUT, PROMPT, Transcript

_REPL_WORDS = {"python", "python3", "py"}


class TerminalView(QWidget):
    """A simple terminal for the open project."""

    def __init__(self, ensure_environment, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ensure_environment = ensure_environment
        self.project: Path | None = None
        self.folder: Path | None = None
        self.command: Command | None = None
        self.python_prompt = False  # True while the >>> prompt runs
        self.history: list[str] = []
        self._history_index = 0
        #: True while waiting for the project's environment before a command.
        self.waiting = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 8, 18, 18)
        layout.setSpacing(10)
        well = QFrame(self)
        well.setObjectName("terminalWell")
        well.setStyleSheet(
            f"#terminalWell {{ background-color: {Colors.WELL}; border: 1px solid rgba(255, 255, 255, 10);"
            " border-radius: 16px; }"
        )
        well_layout = QVBoxLayout(well)
        well_layout.setContentsMargins(16, 12, 10, 12)
        self.transcript = Transcript(well)
        self.transcript.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        well_layout.addWidget(self.transcript)
        layout.addWidget(well, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.prompt = QLabel("", self)
        self.prompt.setFont(code_font(13))
        self.prompt.setStyleSheet(f"color: {Colors.VIOLET_SOFT};")
        row.addWidget(self.prompt)
        self.field = QLineEdit(self)
        self.field.setFont(code_font(14))
        self.field.setPlaceholderText("Type a command, such as python --version")
        self.field.returnPressed.connect(self._submit)
        self.field.installEventFilter(self)
        row.addWidget(self.field, 1)
        self.stop_button = QPushButton("Stop", self)
        self.stop_button.setFont(ui_font(13, QFont.Weight.Medium))
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.hide()
        row.addWidget(self.stop_button)
        layout.addLayout(row)
        self.set_project(None)

    # -- Project ------------------------------------------------------------------------

    def set_project(self, project: Path | None) -> None:
        self.stop()
        self.project = project
        self.folder = project
        self.waiting = False
        self.transcript.reset()
        self.field.setEnabled(project is not None)
        if project is None:
            self.transcript.append_note("Open a folder to use the Terminal.")
        else:
            self.transcript.append_note(
                "This Terminal uses this project's own Python. Try python --version, pip list, "
                "or just python for the >>> prompt."
            )
        self._update_prompt()

    def _update_prompt(self) -> None:
        if self.command is not None:
            self.prompt.setText("\u203a")
            self.field.setPlaceholderText(
                "Type Python, or exit() to leave" if self.python_prompt else "Type here to answer the program"
            )
            return
        if self.folder is None or self.project is None:
            self.prompt.setText("")
            return
        try:
            relative = self.folder.relative_to(self.project.parent).as_posix()
        except ValueError:
            relative = str(self.folder)
        self.prompt.setText(f"{relative} \u203a")
        self.field.setPlaceholderText("Type a command, such as python --version")

    # -- Typing ------------------------------------------------------------------------------

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.field and event.type() == event.Type.KeyPress and self.history:
            if event.key() == Qt.Key.Key_Up:
                self._history_index = max(self._history_index - 1, 0)
                self.field.setText(self.history[self._history_index])
                return True
            if event.key() == Qt.Key.Key_Down:
                self._history_index = min(self._history_index + 1, len(self.history))
                self.field.setText(self.history[self._history_index] if self._history_index < len(self.history) else "")
                return True
        return super().eventFilter(watched, event)

    def _submit(self) -> None:
        text = self.field.text()
        self.field.clear()
        self.run_line(text)

    def run_line(self, text: str) -> None:
        """Handle one line typed into the Terminal."""
        if self.command is not None:
            self.transcript.append_input(text)
            self.command.write(text + "\n")
            return
        if self.project is None or self.folder is None:
            return
        self.transcript.append(self.prompt.text() + " ", PROMPT)
        self.transcript.append_input(text)
        stripped = text.strip()
        if stripped:
            self.history.append(stripped)
        self._history_index = len(self.history)
        if not stripped:
            return
        word = stripped.split()[0].lower()
        if word in ("clear", "cls"):
            self.transcript.reset()
            return
        if word == "cd":
            self._change_folder(stripped[2:].strip())
            return
        self.waiting = True
        self.field.setEnabled(False)
        self._ensure_environment(
            self.project,
            lambda environment, problem: self._start(stripped, environment, problem),
            lambda: self.transcript.append_note("Setting up this project's own Python. This only happens once\u2026"),
        )

    def _change_folder(self, target: str) -> None:
        if not target:
            self.folder = self.project
        else:
            candidate = (self.folder / os.path.expanduser(target.strip('"'))).resolve()
            if candidate.is_dir():
                self.folder = candidate
            else:
                self.transcript.append(f"There's no folder called {target} here.\n", ERROR)
        self._update_prompt()

    # -- Running ------------------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        """True while a command runs or is about to start."""
        return self.waiting or self.command is not None

    def _start(self, line: str, environment, problem: str) -> None:
        self.waiting = False
        self.field.setEnabled(self.project is not None)
        self.field.setFocus()
        if environment is None:
            self.transcript.append_note(problem or "The project's .venv folder was left as it was.")
            return
        variables = environment.activated_environment(clean_environment())
        # Python's newer interactive prompt needs a real console window; the
        # basic one works here.
        variables["PYTHON_BASIC_REPL"] = "1"
        words = line.split()
        if len(words) == 1 and words[0].lower() in _REPL_WORDS:
            program, arguments, native = str(environment.python), ["-i", "-u"], None
            self.python_prompt = True
        else:
            self.python_prompt = False
            line = _use_project_python(line)
            if sys.platform == "win32":
                program = os.environ.get("COMSPEC", "cmd.exe")
                arguments = []
                native = f'/d /s /c "chcp 65001>nul & {line}"'
            else:
                program, arguments, native = "/bin/sh", ["-c", line], None
        command = Command(program, arguments, variables, self.folder, native, parent=self)
        command.output.connect(lambda text: self.transcript.append(text, OUTPUT))
        command.finished.connect(lambda code, _output: self._finished(command, code))
        self.command = command
        self.stop_button.show()
        self._update_prompt()
        command.start()

    def _finished(self, command: Command, code: int) -> None:
        if command is not self.command:
            return
        self.transcript.flush()
        if command.stopped:
            self.transcript.append_note("Stopped")
        elif code not in (0, -1):
            self.transcript.append_note(f"Ended with exit code {code}")
        self.command = None
        self.stop_button.hide()
        self._update_prompt()
        command.deleteLater()

    def stop(self) -> None:
        if self.command is not None:
            self.command.stop()

    def shutdown(self) -> None:
        if self.command is not None:
            command = self.command
            command.blockSignals(True)
            command.stop()
            command.wait(2000)
            self.command = None


def _use_project_python(line: str) -> str:
    """Make ``py``, ``python3`` and ``pip3`` mean the project's own Python on
    Windows, where those names would otherwise find other installations."""
    if sys.platform != "win32":
        return line
    return re.sub(r"^\s*(py|python3)(?=\s|$)", "python", re.sub(r"^\s*pip3(?=\s|$)", "pip", line))
