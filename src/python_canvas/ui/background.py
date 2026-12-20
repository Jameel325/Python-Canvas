"""Doing slow work, such as asking a website something, without freezing the window."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class BackgroundTask(QObject):
    """Runs *function* on another thread. ``finished`` brings the result (or the
    exception it raised) back to the window's thread."""

    finished = Signal(object, object)  # result, error

    def __init__(self, function: Callable[[], object], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._function = function

    def start(self) -> None:
        QThreadPool.globalInstance().start(_Job(self))

    def _run(self) -> None:
        try:
            result = self._function()
        except Exception as error:  # handed to the window thread, which shows it
            self.finished.emit(None, error)
        else:
            self.finished.emit(result, None)


class _Job(QRunnable):
    def __init__(self, task: BackgroundTask) -> None:
        super().__init__()
        self._task = task

    def run(self) -> None:  # noqa: D401 (Qt naming)
        self._task._run()
