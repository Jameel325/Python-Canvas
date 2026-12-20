"""Open files and automatic saving.

Each file opened in the editor becomes an :class:`OpenFile`, which holds the
text (as a ``QTextDocument`` with its own undo history) and knows how to save
it back in the same format it was read in.

Files stay open in the background after switching to another file, so
undo still works when you come back to them.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QTextCursor, QTextDocument

from python_canvas.core.files import (
    FileOperationError,
    TextFile,
    disk_stamp,
    read_text_file,
    write_text_file,
)
from python_canvas.ui.editor.highlighter import PythonHighlighter

PYTHON_SUFFIXES = (".py", ".pyw")


class OpenFile(QObject):
    """One file shown in the editor.

    ``save_state_changed`` is emitted with ``"saved"``, ``"editing"`` or
    ``"error"`` whenever the save state changes.
    """

    save_state_changed = Signal(str)

    def __init__(self, path: Path, text_file: TextFile, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path = path
        self.newline = text_file.newline
        self.bom = text_file.bom
        self.document = QTextDocument(self)
        self.document.setPlainText(text_file.text)
        self.highlighter = PythonHighlighter(self.document) if self.is_python else None
        self.document.setModified(False)
        self.stamp = disk_stamp(path)
        self.error: str | None = None
        self.prepared = False  # set once the editor has applied its spacing
        self.document.modificationChanged.connect(self._on_modification_changed)

    @classmethod
    def load(cls, path: Path, parent: QObject | None = None) -> OpenFile:
        """Open *path*. Raises ``FileOperationError`` if it can't be shown."""
        return cls(path, read_text_file(path), parent)

    @property
    def is_python(self) -> bool:
        return self.path.suffix.lower() in PYTHON_SUFFIXES

    @property
    def is_modified(self) -> bool:
        return self.document.isModified()

    @property
    def save_state(self) -> str:
        if self.error:
            return "error"
        return "editing" if self.is_modified else "saved"

    def text(self) -> str:
        return self.document.toPlainText()

    def save(self) -> bool:
        """Write the text to disk if it changed. Returns True on success."""
        if not self.is_modified and not self.error:
            return True
        try:
            write_text_file(self.path, self.text(), self.newline, self.bom)
        except FileOperationError as error:
            self.error = str(error)
            self.save_state_changed.emit("error")
            return False
        self.error = None
        self.stamp = disk_stamp(self.path)
        self.document.setModified(False)
        self.save_state_changed.emit("saved")
        return True

    def sync_with_disk(self) -> str:
        """Notice changes made by other programs (including the learner's own
        program writing to a file that is open here).

        Returns ``"same"``, ``"reloaded"``, ``"missing"`` or ``"kept"`` (the
        file changed on disk, but there are unsaved edits here, which win).
        """
        stamp = disk_stamp(self.path)
        if stamp is None:
            return "missing"
        if stamp == self.stamp:
            return "same"
        if self.is_modified:
            return "kept"
        try:
            text_file = read_text_file(self.path)
        except FileOperationError:
            return "same"
        self.stamp = stamp
        if text_file.text == self.text():
            return "same"
        self.newline, self.bom = text_file.newline, text_file.bom
        # Replace the text through a cursor so the change can be undone.
        cursor = QTextCursor(self.document)
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text_file.text)
        cursor.endEditBlock()
        self.document.setModified(False)
        return "reloaded"

    def _on_modification_changed(self, modified: bool) -> None:
        if modified:
            self.save_state_changed.emit("editing")
        elif not self.error:
            # Back in step with the disk, for example after reloading a file
            # that another program changed.
            self.save_state_changed.emit("saved")
