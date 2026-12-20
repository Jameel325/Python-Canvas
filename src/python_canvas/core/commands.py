"""Running a command in the background, such as ``pip install`` or a line
typed into the Terminal, with its output arriving as it is printed."""

from __future__ import annotations

import codecs
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from python_canvas.core.process_tree import kill_tree


class Command(QObject):
    """One command. Output (both streams together) arrives through ``output``."""

    output = Signal(str)
    #: The exit code (-1 if it couldn't start or was stopped) and all output.
    finished = Signal(int, str)

    def __init__(
        self,
        program: str,
        arguments: list[str],
        environment: dict[str, str],
        folder: Path | None = None,
        native_arguments: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.setProgram(program)
        self._process.setArguments(arguments)
        if native_arguments is not None and sys.platform == "win32":
            # cmd.exe needs its command line exactly as typed.
            self._process.setNativeArguments(native_arguments)
        qt_environment = QProcessEnvironment()
        for name, value in environment.items():
            qt_environment.insert(name, value)
        self._process.setProcessEnvironment(qt_environment)
        if folder is not None:
            self._process.setWorkingDirectory(str(folder))
        if sys.platform != "win32":
            self._process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self._process.readyReadStandardOutput.connect(self._read)
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._held_return = False
        self._collected: list[str] = []
        self._stopped = False
        self._done = False

    def start(self) -> None:
        self._process.start()

    def is_running(self) -> bool:
        return self._process.state() != QProcess.ProcessState.NotRunning

    def write(self, text: str) -> None:
        """Send *text* to the command, as if typed into it."""
        if self.is_running():
            self._process.write(text.encode("utf-8"))

    def stop(self) -> None:
        """End the command and everything it started."""
        if not self.is_running():
            return
        self._stopped = True
        pid = int(self._process.processId())
        if pid:
            kill_tree(pid, process_group=sys.platform != "win32")
        self._process.kill()

    @property
    def stopped(self) -> bool:
        return self._stopped

    def wait(self, milliseconds: int = 3000) -> bool:
        return not self.is_running() or self._process.waitForFinished(milliseconds)

    def _read(self, final: bool = False) -> None:
        data = bytes(self._process.readAllStandardOutput().data())
        text = self._decoder.decode(data, final)
        if self._held_return:
            text = "\r" + text
            self._held_return = False
        if text.endswith("\r") and not final:
            text, self._held_return = text[:-1], True
        text = text.replace("\r\n", "\n")
        if text:
            self._collected.append(text)
            self.output.emit(text)

    def _on_finished(self, exit_code: int, status: QProcess.ExitStatus) -> None:
        self._read(final=True)
        crashed = status == QProcess.ExitStatus.CrashExit
        self._finish(-1 if crashed or self._stopped else exit_code)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            message = f"Couldn't start {Path(self._process.program()).name}: {self._process.errorString()}\n"
            self._collected.append(message)
            self.output.emit(message)
            self._finish(-1)

    def _finish(self, code: int) -> None:
        if not self._done:
            self._done = True
            self.finished.emit(code, "".join(self._collected))
