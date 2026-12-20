"""Background jobs that get Python ready: checking the runtime and creating a
project's environment. Both run as separate processes, so the window stays
responsive while they work.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from python_canvas.core.environment import READY, ProjectEnvironment
from python_canvas.core.runtime import PROBE_CODE, Runtime, RuntimeInfo, clean_environment


def _environment(values: dict[str, str]) -> QProcessEnvironment:
    environment = QProcessEnvironment()
    for name, value in values.items():
        environment.insert(name, value)
    return environment


class RuntimeProbe(QObject):
    """Asks the runtime for its version without blocking the window."""

    finished = Signal(object, str)  # RuntimeInfo or None, problem description

    def __init__(self, runtime: Runtime, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.runtime = runtime
        self._process = QProcess(self)
        self._process.setProcessEnvironment(_environment(clean_environment()))
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)
        self._done = False

    def start(self) -> None:
        self._process.start(str(self.runtime.executable), ["-I", "-c", PROBE_CODE])

    def _on_finished(self, exit_code: int, _status) -> None:
        output = bytes(self._process.readAllStandardOutput().data()).decode("utf-8", "replace").strip()
        try:
            version, base = json.loads(output.splitlines()[-1])
            info = RuntimeInfo(version=tuple(version), base_executable=Path(base))
        except (ValueError, IndexError, TypeError):
            self._emit(None, "Python Canvas's built-in Python didn't start properly.")
            return
        self._emit(info, "")

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._emit(None, "Python Canvas's built-in Python couldn't be started.")

    def _emit(self, info, problem: str) -> None:
        if not self._done:
            self._done = True
            self.finished.emit(info, problem)


class EnvironmentBuilder(QObject):
    """Creates a project's ``.venv`` with ``python -m venv``."""

    finished = Signal(bool, str)  # success, problem description

    #: Give up if creating the environment takes longer than this.
    TIMEOUT_MS = 240_000

    def __init__(self, environment: ProjectEnvironment, with_pip: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.environment = environment
        self.with_pip = with_pip
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.setProcessEnvironment(_environment(clean_environment()))
        self._process.setWorkingDirectory(str(environment.project))
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.TIMEOUT_MS)
        self._timer.timeout.connect(self._on_timeout)
        self._done = False

    def start(self) -> None:
        self._timer.start()
        self._process.start(str(self.environment.runtime.executable), self.environment.create_arguments(self.with_pip))

    def cancel(self) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(2000)
        self._emit(False, "Setting up was cancelled.")

    def is_running(self) -> bool:
        return self._process.state() != QProcess.ProcessState.NotRunning

    def _on_finished(self, exit_code: int, _status) -> None:
        self._timer.stop()
        output = bytes(self._process.readAll().data()).decode("utf-8", "replace").strip()
        status = self.environment.status()
        if exit_code == 0 and status.state == READY:
            self._emit(True, "")
        else:
            detail = output.splitlines()[-1] if output else status.detail
            self._emit(False, detail or "Python couldn't create the project's environment.")

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._timer.stop()
            self._emit(False, "Python Canvas's built-in Python couldn't be started.")

    def _on_timeout(self) -> None:
        self._process.kill()
        self._emit(False, "Setting up the project took too long, so it was stopped.")

    def _emit(self, success: bool, problem: str) -> None:
        if not self._done:
            self._done = True
            self.finished.emit(success, problem)
