"""The data behind the file list: the folders and files of the open project.

This is a small model of our own rather than Qt's ``QFileSystemModel``. Qt's
model watches folders using operating system handles, and on Windows those
handles can stop a watched folder from being renamed or deleted. This model
simply re-reads the folders that are open in the list when asked to
(:meth:`ProjectTreeModel.refresh`), which is quick for learner-sized projects.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel

from python_canvas.core.files import is_hidden

PATH_ROLE = Qt.ItemDataRole.UserRole + 1
IS_DIR_ROLE = Qt.ItemDataRole.UserRole + 2
LOADED_ROLE = Qt.ItemDataRole.UserRole + 3

#: Folders with more entries than this only show the first ones.
MAX_ENTRIES = 2000


def list_folder(folder: Path) -> list[tuple[str, bool]]:
    """The visible entries of *folder* as ``(name, is_folder)``: folders first,
    then files, each sorted alphabetically ignoring case."""
    entries: list[tuple[str, bool]] = []
    try:
        with os.scandir(folder) as scan:
            for entry in scan:
                if is_hidden(entry.name):
                    continue
                try:
                    is_dir = entry.is_dir()
                except OSError:
                    is_dir = False
                entries.append((entry.name, is_dir))
                if len(entries) >= MAX_ENTRIES:
                    break
    except OSError:
        return []
    entries.sort(key=lambda item: (not item[1], item[0].casefold(), item[0]))
    return entries


class ProjectTreeModel(QStandardItemModel):
    """Folders and files of one project folder, loaded as folders are opened."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.root_path: Path | None = None

    def set_root(self, folder: Path | None) -> None:
        self.clear()
        self.root_path = folder
        if folder is not None:
            self._fill(self.invisibleRootItem(), folder)

    def _make_item(self, folder: Path, name: str, is_dir: bool) -> QStandardItem:
        item = QStandardItem(name)
        item.setEditable(False)
        item.setData(str(folder / name), PATH_ROLE)
        item.setData(is_dir, IS_DIR_ROLE)
        item.setData(False, LOADED_ROLE)
        return item

    def _fill(self, parent: QStandardItem, folder: Path) -> None:
        for name, is_dir in list_folder(folder):
            parent.appendRow(self._make_item(folder, name, is_dir))
        parent.setData(True, LOADED_ROLE)

    @staticmethod
    def path_of(index: QModelIndex) -> Path | None:
        value = index.data(PATH_ROLE)
        return Path(value) if value else None

    @staticmethod
    def is_folder(index: QModelIndex) -> bool:
        return bool(index.data(IS_DIR_ROLE))

    def ensure_loaded(self, index: QModelIndex) -> None:
        """Read a folder's contents the first time it is opened in the list."""
        item = self.itemFromIndex(index)
        if item is None or not item.data(IS_DIR_ROLE) or item.data(LOADED_ROLE):
            return
        self._fill(item, Path(item.data(PATH_ROLE)))

    def refresh(self) -> None:
        """Bring the list up to date with the disk, keeping open folders open."""
        if self.root_path is None:
            return
        self._sync(self.invisibleRootItem(), self.root_path)

    def _sync(self, parent: QStandardItem, folder: Path) -> None:
        wanted = list_folder(folder)
        wanted_names = {name for name, _ in wanted}
        # Remove entries that disappeared (or changed between file and folder).
        kinds = dict(wanted)
        for row in range(parent.rowCount() - 1, -1, -1):
            child = parent.child(row)
            name = child.text()
            if name not in wanted_names or kinds[name] != bool(child.data(IS_DIR_ROLE)):
                parent.removeRow(row)
        # Insert new entries in sorted position.
        present = {parent.child(row).text(): row for row in range(parent.rowCount())}
        for position, (name, is_dir) in enumerate(wanted):
            if name not in present:
                # Pass a list: PySide6's single-item form inserts an empty row.
                parent.insertRow(position, [self._make_item(folder, name, is_dir)])
        # Recurse into folders that have been opened before.
        for row in range(parent.rowCount()):
            child = parent.child(row)
            if child.data(IS_DIR_ROLE) and child.data(LOADED_ROLE):
                self._sync(child, Path(child.data(PATH_ROLE)))

    def index_for_path(self, path: Path) -> QModelIndex:
        """Find *path* in the model, opening the folders on the way."""
        if self.root_path is None:
            return QModelIndex()
        try:
            parts = path.relative_to(self.root_path).parts
        except ValueError:
            return QModelIndex()
        parent = self.invisibleRootItem()
        item = None
        for part in parts:
            if parent is not self.invisibleRootItem() and not parent.data(LOADED_ROLE):
                self._fill(parent, Path(parent.data(PATH_ROLE)))
            item = next((parent.child(r) for r in range(parent.rowCount()) if parent.child(r).text() == part), None)
            if item is None:
                return QModelIndex()
            parent = item
        return item.index() if item is not None else QModelIndex()

    def all_paths(self) -> list[Path]:
        """Every path currently loaded in the model (used by tests)."""
        paths: list[Path] = []

        def walk(parent: QStandardItem) -> None:
            for row in range(parent.rowCount()):
                child = parent.child(row)
                paths.append(Path(child.data(PATH_ROLE)))
                walk(child)

        walk(self.invisibleRootItem())
        return paths
