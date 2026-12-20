"""Running a learner's program in a separate process.

The program always runs in its own process, so a crash or an endless loop can
never freeze Python Canvas. It is started through the launcher (see
``python_canvas/launcher/launcher.py``) with:

* the project's own Python,
* unbuffered output, so text appears the moment it is printed,
* UTF-8 for all text, so every language displays correctly,
* the program's own folder as the working directory, so
  ``open("data.txt")`` finds a file sitting next to the program.

Stop ends the program and everything it started (see ``process_tree``).
"""

from __future__ import annotations

import codecs
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from python_canvas.core import channel
from python_canvas.core.process_tree import kill_tree

LAUNCHER = Path(__file__).resolve().parent.parent / "launcher" / "launcher.py"

STDOUT = "stdout"
STDERR = "stderr"

#: How much of the program's error output is kept for explaining errors.
_STDERR_LIMIT = 256 * 1024


@dataclass
class RunResult:
    """How a run ended."""

    exit_code: int | None = None
    #: True when the learner pressed Stop.
    stopped: bool = False
    #: A message when the program couldn't be started at all.
    failed_to_start: str = ""
    #: The end of what the program wrote to its error output.
    stderr: str = ""
    #: The launcher's report about the error that stopped the program.
    report: dict | None = None
    duration: float = 0.0
    extra: dict = field(default_factory=dict)

    @property
    def succeeded(self) -> bool:
        return not self.stopped and not self.failed_to_start and self.exit_code == 0


class ProgramRunner(QObject):
    """Runs one program once. Create a new runner for every run."""

    #: Text the program printed, and which stream it came from.
    output = Signal(str, str)
    #: The program called ``input()``; the argument is its prompt.
    input_requested = Signal(str)
    started = Signal()
    finished = Signal(object)  # RunResult

    #: After Stop, how long to wait for the process to end before reporting
    #: it as stopped anyway.
    STOP_GRACE_MS = 1500

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        self._process.readyReadStandardOutput.connect(self._read_stdout)
        self._process.readyReadStandardError.connect(self._read_stderr)
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)
        self._process.started.connect(self.started)
        self._token = channel.new_token()
        self._parser = channel.ChannelParser(self._token)
        self._decoders = {
            STDOUT: codecs.getincrementaldecoder("utf-8")(errors="replace"),
            STDERR: codecs.getincrementaldecoder("utf-8")(errors="replace"),
        }
        self._held_return = {STDOUT: False, STDERR: False}
        self._stderr_parts: list[str] = []
        self._stderr_size = 0
        self._report: dict | None = None
        self._stopped = False
        self._done = False
        self._failure = ""
        self._started_at = 0.0
        self._waiting_for_input = False

    # -- Control ------------------------------------------------------------------

    def start(self, interpreter: Path, script: Path, project: Path, environment: dict[str, str]) -> None:
        """Start *script* with *interpreter*. *environment* should come from
        ``runtime.clean_environment()``."""
        process_environment = QProcessEnvironment()
        for name, value in environment.items():
            process_environment.insert(name, value)
        process_environment.insert("PYTHON_CANVAS_CHANNEL", self._token)
        process_environment.insert("PYTHON_CANVAS_PROJECT", str(project))
        self._process.setProcessEnvironment(process_environment)
        self._process.setWorkingDirectory(str(script.parent))
        self._process.setProgram(str(interpreter))
        self._process.setArguments(["-u", "-X", "utf8", str(LAUNCHER), str(script)])
        if sys.platform != "win32":
            # Its own session makes the program the leader of a new process
            # group, so Stop can end the program and its children together.
            self._process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self._started_at = time.monotonic()
        self._process.start()

    def send_input(self, text: str) -> None:
        """Type a line into the program, as if pressing Enter after *text*."""
        if self.is_running():
            self._waiting_for_input = False
            self._process.write((text + "\n").encode("utf-8"))

    def stop(self) -> None:
        """End the program and everything it started."""
        if not self.is_running() or self._done:
            return
        self._stopped = True
        pid = self.pid()
        if pid:
            kill_tree(pid, process_group=sys.platform != "win32")
        self._process.kill()
        QTimer.singleShot(self.STOP_GRACE_MS, self._finish_after_stop)

    def is_running(self) -> bool:
        return self._process.state() != QProcess.ProcessState.NotRunning

    @property
    def waiting_for_input(self) -> bool:
        return self._waiting_for_input

    def pid(self) -> int:
        return int(self._process.processId())

    def wait(self, milliseconds: int = 3000) -> bool:
        """Block until the program ends (used when closing the app)."""
        if not self.is_running():
            return True
        return self._process.waitForFinished(milliseconds)

    # -- Output ---------------------------------------------------------------------

    def _decode(self, stream: str, data: bytes, final: bool = False) -> str:
        text = self._decoders[stream].decode(data, final)
        if self._held_return[stream]:
            text = "\r" + text
            self._held_return[stream] = False
        # Windows ends lines with "\r\n". A "\r" at the very end might be the
        # first half of one, so it waits for the next piece of output.
        if text.endswith("\r") and not final:
            text = text[:-1]
            self._held_return[stream] = True
        return text.replace("\r\n", "\n")

    def _read_stdout(self) -> None:
        text = self._decode(STDOUT, bytes(self._process.readAllStandardOutput().data()))
        self._handle_stdout(self._parser.feed(text))

    def _handle_stdout(self, items) -> None:
        for kind, item in items:
            if kind == channel.TEXT:
                self.output.emit(item, STDOUT)
            elif item.get("type") == "input":
                self._waiting_for_input = True
                self.input_requested.emit(str(item.get("prompt", "")))
            elif item.get("type") == "error":
                report = item.get("report")
                if isinstance(report, dict):
                    self._report = report

    def _read_stderr(self) -> None:
        text = self._decode(STDERR, bytes(self._process.readAllStandardError().data()))
        self._keep_stderr(text)
        if text:
            self.output.emit(text, STDERR)

    def _keep_stderr(self, text: str) -> None:
        self._stderr_parts.append(text)
        self._stderr_size += len(text)
        while self._stderr_size > _STDERR_LIMIT and len(self._stderr_parts) > 1:
            self._stderr_size -= len(self._stderr_parts.pop(0))

    def _drain(self) -> None:
        """Read the last of the output after the program has ended."""
        self._read_stdout()
        self._read_stderr()
        tail = self._decode(STDOUT, b"", final=True)
        self._handle_stdout(self._parser.feed(tail) + self._parser.flush())
        error_tail = self._decode(STDERR, b"", final=True)
        if error_tail:
            self._keep_stderr(error_tail)
            self.output.emit(error_tail, STDERR)

    # -- Ending -----------------------------------------------------------------------

    def _on_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._drain()
        crashed = exit_status == QProcess.ExitStatus.CrashExit
        self._finish(None if crashed and self._stopped else exit_code)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._failure = self._process.errorString() or "The program couldn't be started."
            self._finish(None)

    def _finish_after_stop(self) -> None:
        if not self._done:
            self._finish(None)

    def _finish(self, exit_code: int | None) -> None:
        if self._done:
            return
        self._done = True
        self._waiting_for_input = False
        result = RunResult(
            exit_code=exit_code,
            stopped=self._stopped,
            failed_to_start=self._failure,
            stderr="".join(self._stderr_parts),
            report=self._report,
            duration=time.monotonic() - self._started_at if self._started_at else 0.0,
        )
        self.finished.emit(result)
