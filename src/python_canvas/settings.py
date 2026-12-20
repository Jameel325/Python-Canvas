"""Remembering things between sessions: the open folder, the open file and
the window layout.

Settings are kept in a small INI file in the user's settings folder (on
Windows: ``%APPDATA%\\Python Canvas\\settings.ini``), so they are easy to find
and reset. Nothing secret is ever stored here.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from python_canvas import ORGANIZATION_NAME

_MAX_RECENT = 8


class AppSettings:
    """Typed access to the app's saved settings.

    Pass *path* to use a specific INI file, which tests do to stay isolated.
    """

    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            self._settings = QSettings(
                QSettings.Format.IniFormat,
                QSettings.Scope.UserScope,
                ORGANIZATION_NAME,
                "settings",
            )
        else:
            self._settings = QSettings(str(path), QSettings.Format.IniFormat)

    # -- Folders and files ---------------------------------------------------

    @property
    def last_folder(self) -> Path | None:
        value = self._settings.value("session/last_folder", "", type=str)
        return Path(value) if value else None

    @last_folder.setter
    def last_folder(self, folder: Path | None) -> None:
        self._settings.setValue("session/last_folder", str(folder) if folder else "")
        if folder:
            self._remember_recent(folder)

    @property
    def recent_folders(self) -> list[Path]:
        values = self._settings.value("session/recent_folders", [], type=list) or []
        return [Path(value) for value in values if value]

    def _remember_recent(self, folder: Path) -> None:
        recent = [str(folder)] + [str(p) for p in self.recent_folders if p != folder]
        self._settings.setValue("session/recent_folders", recent[:_MAX_RECENT])

    def last_file_for(self, folder: Path) -> Path | None:
        """The file that was open the last time *folder* was used."""
        value = self._settings.value(f"projects/{_key(folder)}", "", type=str)
        return folder / value if value else None

    def set_last_file_for(self, folder: Path, file: Path | None) -> None:
        key = f"projects/{_key(folder)}"
        if file is None:
            self._settings.remove(key)
            return
        try:
            relative = file.relative_to(folder)
        except ValueError:
            return
        self._settings.setValue(key, relative.as_posix())

    @property
    def project_location(self) -> Path | None:
        """Where the last new project was created."""
        value = self._settings.value("session/project_location", "", type=str)
        return Path(value) if value else None

    @project_location.setter
    def project_location(self, folder: Path) -> None:
        self._settings.setValue("session/project_location", str(folder))

    # -- AI hints (the API key is never stored here; see core/secrets.py) ------

    @property
    def ai(self):
        from python_canvas.core.ai import AiSettings

        defaults = AiSettings()
        value = self._settings.value
        return AiSettings(
            enabled=value("ai/enabled", False, type=bool),
            provider=value("ai/provider", defaults.provider, type=str),
            anthropic_model=value("ai/anthropic_model", defaults.anthropic_model, type=str),
            openai_url=value("ai/openai_url", defaults.openai_url, type=str),
            openai_model=value("ai/openai_model", defaults.openai_model, type=str),
        )

    @ai.setter
    def ai(self, settings) -> None:
        self._settings.setValue("ai/enabled", bool(settings.enabled))
        self._settings.setValue("ai/provider", settings.provider)
        self._settings.setValue("ai/anthropic_model", settings.anthropic_model)
        self._settings.setValue("ai/openai_url", settings.openai_url)
        self._settings.setValue("ai/openai_model", settings.openai_model)

    # -- Window layout ---------------------------------------------------------

    @property
    def window_geometry(self) -> QByteArray | None:
        value = self._settings.value("window/geometry")
        return value if isinstance(value, QByteArray) else None

    @window_geometry.setter
    def window_geometry(self, value: QByteArray) -> None:
        self._settings.setValue("window/geometry", value)

    @property
    def panel_sizes(self) -> list[int]:
        values = self._settings.value("window/panel_sizes", [], type=list) or []
        try:
            return [int(v) for v in values]
        except (TypeError, ValueError):
            return []

    @panel_sizes.setter
    def panel_sizes(self, sizes: list[int]) -> None:
        self._settings.setValue("window/panel_sizes", [int(s) for s in sizes])

    def sync(self) -> None:
        """Write any pending changes to disk now."""
        self._settings.sync()


def _key(folder: Path) -> str:
    """A short, stable key for a folder that is safe to use in an INI file."""
    normalized = str(folder.resolve()).casefold()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:16]
