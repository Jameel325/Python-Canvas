"""The editor card: the open file's name, its save state, the Run and Stop
buttons and the code editor itself.

Work is saved automatically: shortly after you stop typing, when you switch
to another file, before a program runs and when the window loses focus or
closes. There is no Save button to forget.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from python_canvas.core.files import FileOperationError, NotTextFileError
from python_canvas.theme import Colors, ui_font
from python_canvas.ui import icons
from python_canvas.ui.editor.code_editor import CodeEditor
from python_canvas.ui.editor.documents import OpenFile
from python_canvas.ui.empty_state import EmptyState
from python_canvas.ui.widgets import Card, Dot, RunButton, StopButton, file_color

AUTOSAVE_DELAY_MS = 700


class FilePill(QWidget):
    """The rounded label with the open file's name, at the top of the editor."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("filePill")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"#filePill {{ background-color: {Colors.SURFACE}; border-radius: 18px; }}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 7, 15, 7)
        layout.setSpacing(9)
        self._dot = Dot(Colors.VIOLET, 10, self)
        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._name = QLabel(self)
        self._name.setFont(ui_font(15, QFont.Weight.Medium))
        self._name.setStyleSheet(f"color: {Colors.TEXT};")
        layout.addWidget(self._name)
        self.setFixedHeight(36)

    def set_path(self, path: Path | None) -> None:
        self.setVisible(path is not None)
        if path is not None:
            metrics = QFontMetrics(self._name.font())
            self._name.setText(metrics.elidedText(path.name, Qt.TextElideMode.ElideMiddle, 260))
            self._dot.set_color(file_color(path.name))
            self.setToolTip(str(path))

    def name(self) -> str:
        return self._name.text()


class SaveStatus(QWidget):
    """A small "Saved" note with a green tick (or a warning if saving failed)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = ""
        self._font = ui_font(13)
        self.setFixedHeight(20)
        self.set_state("")

    @property
    def state(self) -> str:
        return self._state

    def text(self) -> str:
        return {"saved": "Saved", "editing": "Saving\u2026", "error": "Not saved"}.get(self._state, "")

    def set_state(self, state: str, detail: str = "") -> None:
        self._state = state
        self.setToolTip(detail)
        width = QFontMetrics(self._font).horizontalAdvance(self.text()) + 22 if state else 0
        self.setFixedWidth(width)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), 20)

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._state:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ratio = self.devicePixelRatioF()
        text_left = 0
        if self._state == "saved":
            painter.drawPixmap(QPointF(0, 3.5), icons.pixmap("check", Colors.GREEN, 13, ratio))
            text_left, color = 18, Colors.TEXT_FAINT
        elif self._state == "error":
            painter.drawPixmap(QPointF(0, 3.5), icons.pixmap("warning", Colors.CORAL, 13, ratio))
            text_left, color = 18, Colors.CORAL
        else:
            color = Colors.TEXT_GHOST
        painter.setFont(self._font)
        painter.setPen(QColor(color))
        painter.drawText(self.rect().adjusted(text_left, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
        painter.end()


class EditorCard(Card):
    """The middle card of the window."""

    run_requested = Signal()
    stop_requested = Signal()
    open_folder_requested = Signal()
    new_project_requested = Signal()
    current_file_changed = Signal(object)  # Path or None

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._project: Path | None = None
        self._open_files: dict[Path, OpenFile] = {}
        self._current: OpenFile | None = None
        self._pending_marks: dict[Path, tuple[int, int | None, int | None]] = {}
        self._running = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 16, 18, 12)
        header_layout.setSpacing(0)
        self.file_pill = FilePill(header)
        header_layout.addWidget(self.file_pill)
        header_layout.addSpacing(12)
        self.save_status = SaveStatus(header)
        header_layout.addWidget(self.save_status)
        header_layout.addStretch(1)
        self.stop_button = StopButton(header)
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_requested)
        header_layout.addWidget(self.stop_button)
        header_layout.addSpacing(10)
        self.run_button = RunButton(header)
        self.run_button.clicked.connect(self.run_requested)
        header_layout.addWidget(self.run_button)
        header.setFixedHeight(16 + 42 + 12)
        layout.addWidget(header)

        self._stack = QStackedWidget(self)
        layout.addWidget(self._stack, 1)

        self.editor = CodeEditor(self._stack)
        editor_holder = QWidget(self._stack)
        holder_layout = QVBoxLayout(editor_holder)
        holder_layout.setContentsMargins(0, 4, 4, 14)
        holder_layout.addWidget(self.editor)
        self._stack.addWidget(editor_holder)
        self._editor_page = editor_holder

        self.no_folder_state = EmptyState(
            "Open a folder to start",
            "Python Canvas works with one project folder at a time. Start a new project from a "
            "template, or open a folder that already has your code.",
            show_logo=True,
        )
        self.no_folder_state.add_button("New project", accent=True).clicked.connect(self.new_project_requested)
        self.no_folder_state.add_button("Open folder").clicked.connect(self.open_folder_requested)
        self._stack.addWidget(self.no_folder_state)

        self.no_file_state = EmptyState(
            "Pick a file to edit",
            "Choose a file on the left, or press + to create a new one.",
            icon_name="file",
        )
        self._stack.addWidget(self.no_file_state)

        self.message_state = EmptyState("", icon_name="warning")
        self._stack.addWidget(self.message_state)

        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(AUTOSAVE_DELAY_MS)
        self._autosave.timeout.connect(self.save_current)

        self._show_page(self.no_folder_state)
        self.file_pill.set_path(None)
        self._update_buttons()

    # -- Pages -------------------------------------------------------------------

    def _show_page(self, page: QWidget) -> None:
        self._stack.setCurrentWidget(page)

    def visible_page(self) -> str:
        page = self._stack.currentWidget()
        if page is self._editor_page:
            return "editor"
        if page is self.no_folder_state:
            return "no-folder"
        if page is self.no_file_state:
            return "no-file"
        return "message"

    # -- Project and files --------------------------------------------------------

    def set_project(self, folder: Path | None) -> None:
        """Switch to another project folder, saving and closing open files."""
        self.save_all()
        for open_file in self._open_files.values():
            open_file.deleteLater()
        self._open_files.clear()
        self._pending_marks.clear()
        self._current = None
        self._project = folder
        self.file_pill.set_path(None)
        self.save_status.set_state("")
        self._show_page(self.no_file_state if folder else self.no_folder_state)
        self._update_buttons()
        self.current_file_changed.emit(None)

    @property
    def current_path(self) -> Path | None:
        return self._current.path if self._current else None

    @property
    def current_file(self) -> OpenFile | None:
        return self._current

    def open_file(self, path: Path) -> bool:
        """Show *path* in the editor. Returns False if it can't be shown."""
        if self._current is not None and self._current.path == path:
            return True
        self.save_current()
        open_file = self._open_files.get(path)
        if open_file is None:
            try:
                open_file = OpenFile.load(path, self)
            except NotTextFileError as error:
                self._show_message(path, "This file can't be shown here", str(error))
                return False
            except FileOperationError as error:
                self._show_message(path, "Couldn't open this file", str(error))
                return False
            open_file.save_state_changed.connect(self._on_save_state_changed)
            open_file.document.contentsChanged.connect(self._on_contents_changed)
            self._open_files[path] = open_file
        else:
            open_file.sync_with_disk()
        if not open_file.prepared:
            self.editor.prepare_document(open_file.document)
            open_file.prepared = True
        self._current = open_file
        self.editor.set_document(open_file.document)
        self.file_pill.set_path(path)
        self.save_status.set_state(open_file.save_state, open_file.error or "")
        self._show_page(self._editor_page)
        self._update_buttons()
        pending = self._pending_marks.get(path)
        if pending:
            self.editor.set_error_mark(*pending)
        self.current_file_changed.emit(path)
        return True

    def _show_message(self, path: Path, title: str, message: str) -> None:
        self._current = None
        self.file_pill.set_path(path)
        self.save_status.set_state("")
        self.message_state.set_text(title, message)
        self._show_page(self.message_state)
        self._update_buttons()
        self.current_file_changed.emit(None)

    def close_current(self) -> None:
        self.save_current()
        self._current = None
        self.file_pill.set_path(None)
        self.save_status.set_state("")
        self._show_page(self.no_file_state if self._project else self.no_folder_state)
        self._update_buttons()
        self.current_file_changed.emit(None)

    def forget_path(self, path: Path) -> None:
        """Close every open file at or inside *path* (it was deleted)."""
        for open_path in list(self._open_files):
            if open_path == path or path in open_path.parents:
                open_file = self._open_files.pop(open_path)
                self._pending_marks.pop(open_path, None)
                if open_file is self._current:
                    self._current = None
                    self.file_pill.set_path(None)
                    self.save_status.set_state("")
                    self._show_page(self.no_file_state)
                    self._update_buttons()
                    self.current_file_changed.emit(None)
                open_file.deleteLater()

    def rename_path(self, old: Path, new: Path) -> None:
        """Keep open files working after *old* was renamed to *new*."""
        for open_path in list(self._open_files):
            if open_path == old or old in open_path.parents:
                updated = new / open_path.relative_to(old) if open_path != old else new
                open_file = self._open_files.pop(open_path)
                open_file.path = updated
                self._open_files[updated] = open_file
                if open_path in self._pending_marks:
                    self._pending_marks[updated] = self._pending_marks.pop(open_path)
                if open_file is self._current:
                    self.file_pill.set_path(updated)
                    self._update_buttons()
                    self.current_file_changed.emit(updated)

    # -- Saving ---------------------------------------------------------------------

    def _on_contents_changed(self) -> None:
        if self._current is not None and self._current.is_modified:
            self._autosave.start()

    def _on_save_state_changed(self, state: str) -> None:
        sender = self.sender()
        if sender is self._current:
            self.save_status.set_state(state, self._current.error or "")

    def save_current(self) -> bool:
        """Save the open file now. Returns False if saving failed."""
        self._autosave.stop()
        if self._current is None:
            return True
        return self._current.save()

    def save_all(self) -> bool:
        self._autosave.stop()
        ok = True
        for open_file in self._open_files.values():
            ok = open_file.save() and ok
        return ok

    def sync_with_disk(self) -> None:
        """Pick up changes other programs made to open files."""
        for path, open_file in list(self._open_files.items()):
            result = open_file.sync_with_disk()
            if result == "missing" and not open_file.is_modified:
                self.forget_path(path)

    # -- Running --------------------------------------------------------------------

    def set_running(self, running: bool) -> None:
        self._running = running
        self._update_buttons()

    def _update_buttons(self) -> None:
        runnable = self._current is not None and self._current.is_python
        self.run_button.setEnabled(runnable)
        if runnable:
            self.run_button.setToolTip("Run this file (F5)")
        elif self._current is None:
            self.run_button.setToolTip("Open a Python file (.py) to run it")
        else:
            self.run_button.setToolTip("Only Python files (.py) can be run")
        self.stop_button.setEnabled(self._running)

    # -- Error marks --------------------------------------------------------------------

    def mark_error(self, path: Path, line: int, start_column: int | None = None, end_column: int | None = None) -> None:
        """Highlight the line where an error happened in *path*."""
        self._pending_marks = {path: (line, start_column, end_column)}
        if self._current is not None and self._current.path == path:
            self.editor.set_error_mark(line, start_column, end_column)
        else:
            self.editor.clear_error_mark()

    def clear_error_marks(self) -> None:
        self._pending_marks.clear()
        self.editor.clear_error_mark()

    def show_location(self, path: Path, line: int, column: int = 0) -> bool:
        """Open *path*, put the cursor on *line* and scroll it into view."""
        if not self.open_file(path):
            return False
        self.editor.go_to_line(line, column)
        return True
