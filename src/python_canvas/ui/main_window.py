"""The main window: the title area and the three cards on the dotted canvas."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from python_canvas import APP_NAME
from python_canvas.core import secrets
from python_canvas.core.files import FileOperationError
from python_canvas.core.templates import create_project
from python_canvas.settings import AppSettings
from python_canvas.theme import Sizes
from python_canvas.ui import dialogs
from python_canvas.ui.editor.editor_card import EditorCard
from python_canvas.ui.file_panel import FileCard
from python_canvas.ui.new_project import ask_new_project
from python_canvas.ui.output.ai_panel import AiPanel
from python_canvas.ui.output.output_card import OUTPUT_TAB, OutputCard
from python_canvas.ui.packages_dialog import PackagesDialog
from python_canvas.ui.run_controller import RunController
from python_canvas.ui.settings_dialog import SettingsDialog
from python_canvas.ui.terminal import TerminalView
from python_canvas.ui.widgets import Brand, CanvasBackground, ProjectChip

#: How often open files and the file list are checked for outside changes.
POLL_INTERVAL_MS = 1500


class Header(QWidget):
    """The top strip: the brand on the left, the project chip in the middle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(Sizes.HEADER_HEIGHT)
        layout = QGridLayout(self)
        layout.setContentsMargins(24, 0, 24, 0)
        self.brand = Brand(self)
        layout.addWidget(self.brand, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.chip = ProjectChip(self)
        layout.addWidget(self.chip, 0, 1, Qt.AlignmentFlag.AlignCenter)
        self.right = QHBoxLayout()
        layout.addLayout(self.right, 0, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(2, 1)


class MainWindow(QMainWindow):
    """The Python Canvas window."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self.settings = settings or AppSettings()
        self.project: Path | None = None
        self.setWindowTitle(APP_NAME)

        canvas = CanvasBackground(self)
        self.setCentralWidget(canvas)
        outer = QVBoxLayout(canvas)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = Header(canvas)
        self.header.chip.clicked.connect(self._show_project_menu)
        outer.addWidget(self.header)

        body = QWidget(canvas)
        body_layout = QVBoxLayout(body)
        margin = Sizes.WINDOW_MARGIN
        body_layout.setContentsMargins(margin, 0, margin, margin)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, body)
        self.splitter.setHandleWidth(Sizes.CARD_GAP)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStyleSheet("QSplitter::handle { background: transparent; }")
        body_layout.addWidget(self.splitter)
        outer.addWidget(body, 1)

        self.file_card = FileCard()
        self.editor_card = EditorCard()
        self.output_card = OutputCard()
        self.file_card.setMinimumWidth(170)
        self.editor_card.setMinimumWidth(380)
        self.output_card.setMinimumWidth(320)
        for card in (self.file_card, self.editor_card, self.output_card):
            self.splitter.addWidget(card)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        canvas.set_cards([self.file_card, self.editor_card, self.output_card])
        self.canvas = canvas

        self.file_card.file_activated.connect(self.open_file)
        self.file_card.open_folder_requested.connect(self.choose_folder)
        self.file_card.path_renamed.connect(self._on_path_renamed)
        self.file_card.path_deleted.connect(self._on_path_deleted)
        self.editor_card.open_folder_requested.connect(self.choose_folder)
        self.editor_card.current_file_changed.connect(self._on_current_file_changed)

        self.runs = RunController(self.editor_card, self.output_card, self)
        self.editor_card.run_requested.connect(self.run_current_file)
        self.editor_card.stop_requested.connect(self.runs.stop)
        self.runs.run_finished.connect(self._after_run)
        self.runs.show_location_requested.connect(self.show_error_location)
        self.runs.install_requested.connect(self.open_packages)
        self.file_card.packages_requested.connect(self.open_packages)
        self.editor_card.new_project_requested.connect(self.new_project)
        self.terminal = TerminalView(self.runs.ensure_environment)
        self.output_card.set_terminal(self.terminal)
        #: Replaceable so tests can skip the New project window.
        self.ask_new_project = ask_new_project
        self.ai_panel = AiPanel(lambda: self.settings.ai, secrets.get_api_key)
        self.ai_panel.back_requested.connect(lambda: self.output_card.show_tab(OUTPUT_TAB))
        self.output_card.add_ai_panel(self.ai_panel)
        self.runs.ai_available = self.ai_available
        self.runs.ask_ai_requested.connect(self.ask_ai)
        self.file_card.settings_requested.connect(self.open_settings)

        self._add_action("Open folder", QKeySequence.StandardKey.Open, self.choose_folder)
        self._add_action("New project", QKeySequence("Ctrl+Shift+N"), self.new_project)
        self._add_action("Save", QKeySequence.StandardKey.Save, self.editor_card.save_current)
        self._add_action("Run", QKeySequence(Qt.Key.Key_F5), self.run_current_file)
        self._add_action("Stop", QKeySequence(Qt.Modifier.SHIFT | Qt.Key.Key_F5), self.runs.stop)

        self._poll = QTimer(self)
        self._poll.setInterval(POLL_INTERVAL_MS)
        self._poll.timeout.connect(self.check_for_outside_changes)
        self._poll.start()
        app = QGuiApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._on_application_state_changed)

        self._apply_default_geometry()
        self._update_title()

    # -- Setup helpers ------------------------------------------------------------

    def _add_action(self, text: str, shortcut, slot) -> QAction:
        action = QAction(text, self)
        action.setShortcut(QKeySequence(shortcut))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(slot)
        self.addAction(action)
        return action

    def _apply_default_geometry(self) -> None:
        self._panel_sizes_applied = False
        geometry = self.settings.window_geometry
        if geometry is not None and self.restoreGeometry(geometry):
            return
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        width, height = 1440, 900
        if available is not None:
            width = min(width, int(available.width() * 0.94))
            height = min(height, int(available.height() * 0.92))
        self.resize(width, height)
        if available is not None:
            self.move(available.center() - self.rect().center())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._panel_sizes_applied:
            self._panel_sizes_applied = True
            self.apply_panel_sizes()
            self.runs.prepare()

    def apply_panel_sizes(self) -> None:
        """Use the panel widths from last time, or the design's widths."""
        saved = self.settings.panel_sizes
        if len(saved) == 3 and all(size > 0 for size in saved):
            self.splitter.setSizes(saved)
            return
        total = self.splitter.width() - 2 * Sizes.CARD_GAP
        if total <= 0:
            total = self.width() - 2 * Sizes.WINDOW_MARGIN - 2 * Sizes.CARD_GAP
        files, output = Sizes.FILES_WIDTH, Sizes.OUTPUT_WIDTH
        if total < files + output + 420:
            output = max(320, int(total * 0.32))
            files = max(170, int(total * 0.16))
        self.splitter.setSizes([files, max(total - files - output, 380), output])

    # -- Folders and files -----------------------------------------------------------

    def _show_project_menu(self) -> None:
        menu = QMenu(self)
        menu.addAction("New project\u2026", self.new_project)
        menu.addAction("Open folder\u2026", self.choose_folder)
        recent = [folder for folder in self.settings.recent_folders if folder != self.project and folder.is_dir()]
        if recent:
            menu.addSeparator()
            for folder in recent[:5]:
                menu.addAction(folder.name or str(folder), lambda f=folder: self.open_folder(f)).setToolTip(str(folder))
        chip = self.header.chip
        menu.exec(chip.mapToGlobal(chip.rect().bottomLeft()))

    def new_project(self) -> Path | None:
        """Create a project from a starter template and open it."""
        choice = self.ask_new_project(self, self.settings.project_location)
        if choice is None:
            return None
        template, location, name = choice
        try:
            folder = create_project(location, name, template)
        except FileOperationError as error:
            dialogs.show_problem(self, "Couldn't create the project", str(error))
            return None
        self.settings.project_location = location
        self.open_folder(folder)
        self.open_file(folder / template.main)
        return folder

    def open_packages(self, package: str | None = None) -> PackagesDialog | None:
        """Show the Packages window, optionally ready to install *package*."""
        if self.project is None:
            return None
        dialog = PackagesDialog(self, self.project, self.runs.ensure_environment)
        dialog.packages_changed.connect(self.file_card.refresh)
        dialog.packages_changed.connect(self.editor_card.sync_with_disk)
        if package:
            dialog.start_with(package)
        dialog.open()
        return dialog

    def open_settings(self) -> SettingsDialog:
        dialog = SettingsDialog(self, self.settings)
        dialog.open()
        return dialog

    def ai_available(self) -> bool:
        """True when AI hints are turned on and ready to use."""
        settings = self.settings.ai
        if not settings.enabled:
            return False
        return not settings.needs_key() or bool(secrets.get_api_key(settings.provider))

    def ask_ai(self, view) -> None:
        """Open the AI panel for the error that stopped *view*'s run. Nothing is sent yet."""
        explanation = view.explanation
        path = view.script
        if explanation is not None and explanation.file is not None and self.project is not None:
            candidate = Path(explanation.file)
            if self.project in candidate.parents and candidate.is_file():
                path = candidate
        self.editor_card.save_all()
        try:
            code = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            code = ""
        error = getattr(view, "error_text", "") or (explanation.python_says if explanation else "")
        self.ai_panel.start(path.name, code, error)
        self.output_card.show_ai()

    def choose_folder(self) -> None:
        start = str(self.project or self.settings.last_folder or Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Open a project folder", start)
        if folder:
            self.open_folder(Path(folder))

    def open_folder(self, folder: Path) -> bool:
        """Make *folder* the open project and reopen the file used last time."""
        folder = folder.resolve()
        if not folder.is_dir():
            return False
        # Read this before switching: switching closes the open file, which
        # would otherwise forget the file remembered for this folder.
        last_file = self.settings.last_file_for(folder)
        self.editor_card.save_all()
        self.project = None
        self.editor_card.set_project(folder)
        self.file_card.set_folder(folder)
        self.project = folder
        self.settings.last_folder = folder
        self.terminal.set_project(folder)
        self.header.chip.setText(folder.name or str(folder))
        self._update_title()
        if last_file is not None and last_file.is_file():
            self.open_file(last_file)
        return True

    def open_file(self, path: Path) -> bool:
        opened = self.editor_card.open_file(path)
        self.file_card.select_path(path)
        return opened

    def restore_session(self, folder: Path | None = None) -> None:
        """Open *folder*, or the folder from last time if none is given."""
        folder = folder or self.settings.last_folder
        if folder is not None and folder.is_dir():
            self.open_folder(folder)

    def _on_current_file_changed(self, path) -> None:
        if self.project is not None:
            self.settings.set_last_file_for(self.project, path)

    def _on_path_renamed(self, old: Path, new: Path) -> None:
        self.editor_card.rename_path(old, new)

    def _on_path_deleted(self, path: Path) -> None:
        self.editor_card.forget_path(path)

    # -- Running ---------------------------------------------------------------------------

    def run_current_file(self):
        """Run the file that is open in the editor (the Run button and F5)."""
        path = self.editor_card.current_path
        if self.project is None or path is None or not self.editor_card.run_button.isEnabled():
            return None
        return self.runs.run(path, self.project)

    def show_error_location(self, explanation) -> None:
        """Jump to the line an error explanation points at ("Show line 19")."""
        if explanation.file is None or explanation.line is None:
            return
        path = Path(explanation.file)
        if not self.editor_card.show_location(path, explanation.line, explanation.column or 0):
            return
        self.file_card.select_path(path)
        self.editor_card.mark_error(path, explanation.line, explanation.column, explanation.end_column)

    def _after_run(self, _view, _result) -> None:
        # Programs often create or change files, so show those changes now.
        self.file_card.refresh()
        self.editor_card.sync_with_disk()

    def check_for_outside_changes(self) -> None:
        """Pick up files that other programs created, changed or removed."""
        if self.project is None or not self.isActiveWindow():
            return
        self.file_card.refresh()
        self.editor_card.sync_with_disk()

    def _update_title(self) -> None:
        if self.project is not None:
            self.setWindowTitle(f"{self.project.name} \u2013 {APP_NAME}")
        else:
            self.setWindowTitle(APP_NAME)

    # -- Window events --------------------------------------------------------------------

    def _on_application_state_changed(self, state) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self.editor_card.save_all()
        elif self.project is not None:
            self.file_card.refresh()
            self.editor_card.sync_with_disk()

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.editor_card.save_all()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self.runs.shutdown()
        self.terminal.shutdown()
        self.editor_card.save_all()
        self.settings.window_geometry = self.saveGeometry()
        self.settings.panel_sizes = self.splitter.sizes()
        self.settings.sync()
        super().closeEvent(event)
