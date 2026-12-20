"""The slim file list on the left of the window.

It shows one project folder. Files open with a click; folders open and close
with a click. The + button and the right-click menu create, rename and delete
files and folders. Deleted items go to the Recycle Bin (Trash on Linux).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QFontMetrics, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from python_canvas.core import files
from python_canvas.theme import Colors, ui_font
from python_canvas.ui import dialogs, icons
from python_canvas.ui.empty_state import EmptyState
from python_canvas.ui.file_tree import IS_DIR_ROLE, ProjectTreeModel
from python_canvas.ui.widgets import Card, PaintedButton, RoundIconButton, file_color

ROW_HEIGHT = 41
ROW_GAP = 4


class FileItemDelegate(QStyledItemDelegate):
    """Paints one row of the file list as a rounded pill with a coloured dot."""

    def __init__(self, view: QTreeView) -> None:
        super().__init__(view)
        self._view = view
        self._font = ui_font(14)
        self._selected_font = ui_font(14, QFont.Weight.Medium)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.rect.width(), ROW_HEIGHT + ROW_GAP)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(0, 0, 0, -ROW_GAP)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(Colors.SELECTED_FILE_BG)
            painter.drawRoundedRect(rect, 14, 14)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 9))
            painter.drawRoundedRect(rect, 14, 14)

        name = index.data(Qt.ItemDataRole.DisplayRole) or ""
        is_dir = bool(index.data(IS_DIR_ROLE))
        ratio = painter.device().devicePixelRatioF() if painter.device() else 1.0
        x = rect.left() + 12
        center_y = rect.center().y()
        if is_dir:
            folder = icons.pixmap("folder", Colors.VIOLET_BRIGHT, 14, ratio)
            painter.drawPixmap(QPointF(x - 2, center_y - 7), folder)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(file_color(name)))
            painter.drawRoundedRect(QRectF(x, center_y - 5, 10, 10), 4, 4)
        x += 10 + 11

        right = rect.right() - 10
        if is_dir:
            expanded = self._view.isExpanded(index)
            chevron = icons.pixmap("chevron-down" if expanded else "chevron-right", Colors.TEXT_FAINT, 12, ratio)
            painter.drawPixmap(QPointF(right - 12, center_y - 6), chevron)
            right -= 18

        font = self._selected_font if selected else self._font
        painter.setFont(font)
        painter.setPen(QColor(Colors.SELECTED_FILE_TEXT if selected else "#A9A5C2"))
        text = QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideMiddle, int(right - x))
        painter.drawText(QRectF(x, rect.top(), right - x, rect.height()), Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class FileTreeView(QTreeView):
    """The list itself. Keyboard: Enter opens, F2 renames, Delete deletes."""

    activated_path = Signal(object)
    rename_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, model: ProjectTreeModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModel(model)
        self.setItemDelegate(FileItemDelegate(self))
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(16)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setStyleSheet(
            "QTreeView { background: transparent; outline: none; show-decoration-selected: 0; }"
            "QTreeView::item { background: transparent; }"
            "QTreeView::branch { background: transparent; }"
        )
        self.viewport().setAutoFillBackground(False)
        self.clicked.connect(self._on_clicked)

    def model(self) -> ProjectTreeModel:  # type: ignore[override]
        return super().model()  # type: ignore[return-value]

    def _on_clicked(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        if self.model().is_folder(index):
            self.toggle(index)
        else:
            self.activated_path.emit(self.model().path_of(index))

    def toggle(self, index: QModelIndex) -> None:
        self.model().ensure_loaded(index)
        self.setExpanded(index, not self.isExpanded(index))
        self.viewport().update()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        index = self.currentIndex()
        path = self.model().path_of(index) if index.isValid() else None
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and index.isValid():
            self._on_clicked(index)
            return
        if event.key() == Qt.Key.Key_F2 and path:
            self.rename_requested.emit(path)
            return
        if event.key() == Qt.Key.Key_Delete and path:
            self.delete_requested.emit(path)
            return
        super().keyPressEvent(event)


class ActionRow(PaintedButton):
    """A quiet row with an icon at the bottom of the file list, like "Packages"."""

    def __init__(self, icon_name: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self.setText(text)
        self._font = ui_font(14)
        self.setFixedHeight(38)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        if self.hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 9))
            painter.drawRoundedRect(rect, 12, 12)
        color = Colors.TEXT_SOFT if self.hovered else (Colors.TEXT_MUTED if self.isEnabled() else Colors.TEXT_GHOST)
        icon_color = Colors.TEXT_MUTED if self.isEnabled() else Colors.TEXT_GHOST
        pixmap = icons.pixmap(self._icon_name, icon_color, 17, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(12, rect.center().y() - 8.5), pixmap)
        painter.setFont(self._font)
        painter.setPen(QColor(color))
        painter.drawText(rect.adjusted(12 + 17 + 10, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
        painter.end()


class FileCard(Card):
    """The left card: "Files", the + button and the file list."""

    file_activated = Signal(object)  # Path of a file to open
    open_folder_requested = Signal()
    packages_requested = Signal()
    settings_requested = Signal()
    path_renamed = Signal(object, object)  # old Path, new Path
    path_deleted = Signal(object)  # Path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.folder: Path | None = None
        # Dialog functions can be replaced (tests use this to skip dialogs).
        self.ask_name = dialogs.ask_name
        self.confirm = dialogs.confirm
        self.show_problem = dialogs.show_problem

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 18, 12, 12)
        layout.setSpacing(0)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(8, 0, 6, 0)
        title = QLabel("Files", self)
        title.setFont(ui_font(13, QFont.Weight.Medium))
        title.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.add_button = RoundIconButton("plus", self)
        self.add_button.setToolTip("New file or folder")
        self.add_button.clicked.connect(self._show_add_menu)
        title_row.addWidget(self.add_button)
        layout.addLayout(title_row)
        layout.addSpacing(14)

        self._stack = QStackedWidget(self)
        self.model = ProjectTreeModel(self)
        self.view = FileTreeView(self.model, self._stack)
        self.view.activated_path.connect(self.file_activated)
        self.view.rename_requested.connect(self.rename_path)
        self.view.delete_requested.connect(self.delete_path)
        self.view.customContextMenuRequested.connect(self._show_context_menu)
        self._stack.addWidget(self.view)
        self.empty = EmptyState("No folder open", "Your files will appear here.", icon_name="folder")
        self.empty.add_button("Open folder").clicked.connect(self.open_folder_requested)
        self._stack.addWidget(self.empty)
        layout.addWidget(self._stack, 1)

        #: Space at the bottom of the card for project actions added later
        #: (such as packages and settings).
        self.actions_area = QVBoxLayout()
        self.actions_area.setContentsMargins(0, 6, 0, 0)
        self.actions_area.setSpacing(2)
        layout.addLayout(self.actions_area)
        self.packages_row = ActionRow("box", "Packages", self)
        self.packages_row.setToolTip("Install packages into this project")
        self.packages_row.clicked.connect(self.packages_requested)
        self.actions_area.addWidget(self.packages_row)
        self.settings_row = ActionRow("gear", "Settings", self)
        self.settings_row.clicked.connect(self.settings_requested)
        self.actions_area.addWidget(self.settings_row)

        self._new_file_action = QAction("New file", self)
        self._new_file_action.setShortcut(QKeySequence.StandardKey.New)
        self._new_file_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self._new_file_action.triggered.connect(lambda: self.new_file())
        self.addAction(self._new_file_action)

        self.set_folder(None)

    # -- Folder ------------------------------------------------------------------

    def set_folder(self, folder: Path | None) -> None:
        self.folder = folder
        self.model.set_root(folder)
        self._stack.setCurrentWidget(self.view if folder else self.empty)
        self.add_button.setEnabled(folder is not None)
        self._new_file_action.setEnabled(folder is not None)
        self.packages_row.setEnabled(folder is not None)

    def refresh(self) -> None:
        """Re-read the folder so files created by programs show up."""
        if self.folder is None:
            return
        current = self.selected_path()
        self.model.refresh()
        if current is not None:
            self.select_path(current, quiet=True)

    def selected_path(self) -> Path | None:
        index = self.view.currentIndex()
        return self.model.path_of(index) if index.isValid() else None

    def select_path(self, path: Path | None, quiet: bool = False) -> None:
        """Highlight *path* in the list, opening its folders if needed."""
        if path is None:
            self.view.clearSelection()
            self.view.setCurrentIndex(QModelIndex())
            return
        index = self.model.index_for_path(path)
        if not index.isValid():
            return
        parent = index.parent()
        while parent.isValid():
            self.view.setExpanded(parent, True)
            parent = parent.parent()
        self.view.setCurrentIndex(index)
        if not quiet:
            self.view.scrollTo(index)

    def _target_folder(self, path: Path | None = None) -> Path | None:
        """Where new items go: the given folder, the folder of the given file,
        or the project folder."""
        if self.folder is None:
            return None
        if path is None:
            path = self.selected_path()
        if path is None:
            return self.folder
        return path if path.is_dir() else path.parent

    # -- Menus ---------------------------------------------------------------------

    def _show_add_menu(self) -> None:
        menu = self._build_menu(None, include_item_actions=False)
        menu.exec(self.add_button.mapToGlobal(self.add_button.rect().bottomLeft()))

    def _show_context_menu(self, position) -> None:
        if self.folder is None:
            return
        index = self.view.indexAt(position)
        path = self.model.path_of(index) if index.isValid() else None
        if path is not None:
            self.view.setCurrentIndex(index)
        menu = self._build_menu(path, include_item_actions=path is not None)
        menu.exec(self.view.viewport().mapToGlobal(position))

    def _build_menu(self, path: Path | None, include_item_actions: bool) -> QMenu:
        menu = QMenu(self)
        target = self._target_folder(path)
        menu.addAction(icons.icon("file", Colors.TEXT_MUTED), "New file", lambda: self.new_file(target))
        menu.addAction(icons.icon("folder", Colors.TEXT_MUTED), "New folder", lambda: self.new_folder(target))
        if include_item_actions and path is not None:
            menu.addSeparator()
            menu.addAction("Rename\u2026", lambda: self.rename_path(path))
            menu.addAction(f"Move to {files.trash_name()}", lambda: self.delete_path(path))
        menu.addSeparator()
        reveal_target = path.parent if path is not None and path.is_file() else (path or self.folder)
        label = "Show in File Explorer" if _is_windows() else "Show in file manager"
        menu.addAction(label, lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(reveal_target))))
        return menu

    # -- Operations --------------------------------------------------------------------

    def new_file(self, folder: Path | None = None) -> Path | None:
        folder = folder or self._target_folder()
        if folder is None:
            return None
        name = self.ask_name(
            self,
            "New file",
            files.unique_name(folder),
            "Names without an ending become Python files, so \u201cgame\u201d becomes \u201cgame.py\u201d.",
            "Create",
            lambda text: _new_name_problem(folder, files.with_default_extension(text)),
        )
        if not name:
            return None
        try:
            path = files.create_file(folder, files.with_default_extension(name))
        except files.FileOperationError as error:
            self.show_problem(self, "Couldn't create the file", str(error))
            return None
        self.refresh()
        self.select_path(path)
        self.file_activated.emit(path)
        return path

    def new_folder(self, folder: Path | None = None) -> Path | None:
        folder = folder or self._target_folder()
        if folder is None:
            return None
        name = self.ask_name(
            self,
            "New folder",
            files.unique_name(folder, "new folder", ""),
            "",
            "Create",
            lambda text: _new_name_problem(folder, text.strip()),
        )
        if not name:
            return None
        try:
            path = files.create_folder(folder, name)
        except files.FileOperationError as error:
            self.show_problem(self, "Couldn't create the folder", str(error))
            return None
        self.refresh()
        self.select_path(path)
        return path

    def rename_path(self, path: Path) -> Path | None:
        def problem(text: str) -> str | None:
            text = text.strip()
            if text == path.name:
                return None
            issue = files.validate_name(text)
            if issue:
                return issue
            target = path.with_name(text)
            if target.exists() and text.casefold() != path.name.casefold():
                return f"There is already something called \u201c{text}\u201d here."
            return None

        name = self.ask_name(self, f"Rename \u201c{path.name}\u201d", path.name, "", "Rename", problem)
        if not name or name == path.name:
            return None
        try:
            new_path = files.rename(path, name)
        except files.FileOperationError as error:
            self.show_problem(self, "Couldn't rename", str(error))
            return None
        self.refresh()
        self.select_path(new_path)
        self.path_renamed.emit(path, new_path)
        return new_path

    def delete_path(self, path: Path) -> bool:
        if self.folder is not None and path == self.folder:
            return False
        trash = files.trash_name()
        kind = "folder" if path.is_dir() else "file"
        extra = " and everything in it" if path.is_dir() else ""
        if not self.confirm(
            self,
            f"Move to the {trash}?",
            f"\u201c{path.name}\u201d{extra} will move to the {trash}. You can restore the {kind} "
            f"from there if you change your mind.",
            f"Move to {trash}",
        ):
            return False
        try:
            files.move_to_trash(path)
        except files.FileOperationError as error:
            self.show_problem(self, "Couldn't delete", str(error))
            return False
        self.refresh()
        self.path_deleted.emit(path)
        return True


def _new_name_problem(folder: Path, name: str) -> str | None:
    issue = files.validate_name(name)
    if issue:
        return issue
    if (folder / name).exists():
        return f"There is already something called \u201c{name}\u201d here."
    return None


def _is_windows() -> bool:
    import sys

    return sys.platform == "win32"
