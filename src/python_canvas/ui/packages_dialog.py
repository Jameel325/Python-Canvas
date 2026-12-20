"""The Packages window: install packages from PyPI into the project.

Installing happens in three clear steps, each started by the learner:

1. Look up the package by name on PyPI and see what it is.
2. See exactly what will be installed (pip works this out without
   installing anything).
3. Install it into the project's own environment. It is then also written
   into ``requirements.txt``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from python_canvas.core import packages, pypi
from python_canvas.core.commands import Command
from python_canvas.core.known_packages import KNOWN_PACKAGES, package_for
from python_canvas.core.runtime import clean_environment
from python_canvas.theme import Colors, code_font, ui_font
from python_canvas.ui.background import BackgroundTask

_WELL_KNOWN = {packages.normalize(name) for name in KNOWN_PACKAGES.values()}


def _label(text: str = "", size: int = 13, color: str = Colors.TEXT_MUTED, weight=QFont.Weight.Normal) -> QLabel:
    label = QLabel(text)
    label.setFont(ui_font(size, weight))
    label.setStyleSheet(f"color: {color};")
    label.setWordWrap(True)
    return label


class PackagesDialog(QDialog):
    """Shows the project's packages and installs new ones."""

    #: A package was installed, so files such as requirements.txt changed.
    packages_changed = Signal()

    def __init__(
        self,
        parent: QWidget | None,
        project: Path,
        ensure_environment: Callable,
        lookup: Callable[[str], pypi.PackageInfo] | None = None,
    ) -> None:
        super().__init__(parent)
        self.project = project
        self._ensure_environment = ensure_environment
        self._lookup = lookup
        self._info: pypi.PackageInfo | None = None
        self._preview: list[tuple[str, str]] = []
        self._command: Command | None = None
        self._task: BackgroundTask | None = None
        self.setWindowTitle("Packages")
        self.setMinimumSize(560, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(_label("Packages", 18, Colors.TEXT_STRONG, QFont.Weight.Bold))
        layout.addWidget(
            _label(
                "Packages are extra code other people share on PyPI, the Python Package Index. "
                "They are installed into this project only."
            )
        )

        search = QHBoxLayout()
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText("Package name, for example requests")
        self.name_field.returnPressed.connect(self.look_up)
        search.addWidget(self.name_field, 1)
        self.look_up_button = QPushButton("Look up")
        self.look_up_button.setProperty("accent", True)
        self.look_up_button.clicked.connect(self.look_up)
        search.addWidget(self.look_up_button)
        layout.addLayout(search)

        self.card = QFrame()
        self.card.setObjectName("packageCard")
        self.card.setStyleSheet(
            f"#packageCard {{ background-color: {Colors.SURFACE_LOW}; border: 1px solid rgba(255,255,255,18);"
            " border-radius: 14px; }"
        )
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        self.card_title = _label("", 15, Colors.TEXT, QFont.Weight.Bold)
        self.card_summary = _label("", 13, Colors.TEXT_SOFT)
        self.card_link = _label("", 12)
        self.card_link.setOpenExternalLinks(True)
        self.card_link.setTextFormat(Qt.TextFormat.RichText)
        self.card_warning = _label(
            "Check that this is the package you meant: different packages can have very similar names.",
            12,
            Colors.CORAL_SOFT,
        )
        self.preview_label = _label("", 13, Colors.TEXT_SOFT)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.install_button = QPushButton("Install\u2026")
        self.install_button.setProperty("accent", True)
        self.install_button.clicked.connect(self.prepare_install)
        buttons.addWidget(self.install_button)
        for widget in (self.card_title, self.card_summary, self.card_link, self.card_warning, self.preview_label):
            card_layout.addWidget(widget)
        card_layout.addLayout(buttons)
        self.card.hide()
        layout.addWidget(self.card)

        self.status = _label("", 13)
        layout.addWidget(self.status)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(code_font(12))
        self.log.setMaximumBlockCount(2000)
        self.log.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {Colors.WELL}; border: 1px solid rgba(255,255,255,15);"
            f" border-radius: 12px; padding: 6px; color: {Colors.OUTPUT_TEXT}; }}"
        )
        self.log.hide()
        layout.addWidget(self.log, 1)

        layout.addWidget(_label("Installed in this project", 13, Colors.TEXT_SOFT, QFont.Weight.Medium))
        self.installed = _label("", 13)
        self.installed.setFont(code_font(13))
        layout.addWidget(self.installed)
        footer = QHBoxLayout()
        self.requirements_button = QPushButton("Install everything in requirements.txt")
        self.requirements_button.clicked.connect(self.install_requirements)
        footer.addWidget(self.requirements_button)
        footer.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        layout.addStretch(0)
        layout.addLayout(footer)

        self.refresh_installed()

    # -- Busy state ---------------------------------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        for widget in (self.look_up_button, self.install_button, self.requirements_button, self.name_field):
            widget.setEnabled(not busy)

    @property
    def busy(self) -> bool:
        return (self._command is not None and self._command.is_running()) or self._task is not None

    def _show_status(self, text: str, color: str = Colors.TEXT_MUTED) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")

    # -- Installed packages ---------------------------------------------------------------

    def refresh_installed(self) -> None:
        self.requirements_button.setVisible(bool(packages.read_requirements(self.project)))
        python = self._environment_python()
        if python is None:
            self.installed.setText("None yet.")
            return
        command = Command(str(python), packages.list_arguments(), clean_environment(), self.project, parent=self)
        command.finished.connect(lambda _code, output: self._show_installed(packages.parse_installed(output)))
        command.start()

    def _environment_python(self) -> Path | None:
        from python_canvas.core.environment import VENV_FOLDER

        venv = self.project / VENV_FOLDER
        for candidate in (venv / "Scripts" / "python.exe", venv / "bin" / "python"):
            if candidate.exists():
                return candidate
        return None

    def _show_installed(self, installed: list[tuple[str, str]]) -> None:
        self.installed_packages = installed
        self.installed.setText("\n".join(f"{name} {version}" for name, version in installed) or "None yet.")

    # -- 1. Look up ---------------------------------------------------------------------------

    def start_with(self, name: str) -> None:
        """Look up *name* and show what installing it would install, in one go
        (used by the "Install" button in error explanations)."""
        self.name_field.setText(name)
        self.look_up(then_prepare=True)

    def look_up(self, then_prepare: bool = False) -> None:
        name = self.name_field.text().strip()
        if not packages.is_valid_name(name):
            self._show_status("Type a package name, such as requests.", Colors.CORAL)
            return
        mapped = package_for(name)
        if mapped and packages.normalize(mapped) != packages.normalize(name):
            # People often type the name they import, such as cv2.
            self._show_status(f"\u201c{name}\u201d is imported from the package {mapped}, so that's what's shown.")
            name = mapped
        else:
            self._show_status("Looking it up on PyPI\u2026")
        self.card.hide()
        self._set_busy(True)
        lookup = self._lookup or pypi.lookup
        self._task = BackgroundTask(lambda: lookup(name), self)
        self._task.finished.connect(lambda info, error: self._looked_up(info, error, then_prepare))
        self._task.start()

    def _looked_up(self, info: pypi.PackageInfo | None, error: Exception | None, then_prepare: bool) -> None:
        self._task = None
        self._set_busy(False)
        if error is not None or info is None:
            self._show_status(str(error) if error else "Nothing was found.", Colors.CORAL)
            return
        self._info = info
        self._preview = []
        if not self.status.text().startswith("\u201c"):
            self._show_status("")
        self.card_title.setText(f"{info.name}  {info.version}")
        self.card_summary.setText(info.summary or "No description.")
        self.card_link.setText(f'<a style="color:{Colors.VIOLET_SOFT}" href="{info.page}">{info.page}</a>')
        self.card_warning.setVisible(packages.normalize(info.name) not in _WELL_KNOWN)
        self.preview_label.hide()
        self.install_button.setText("Install\u2026")
        self.card.show()
        if then_prepare:
            self.prepare_install()

    # -- 2. Preview ------------------------------------------------------------------------------

    def prepare_install(self) -> None:
        if self._info is None:
            return
        if self._preview:
            self.install()
            return
        self._set_busy(True)
        self._show_status("Getting this project's environment ready\u2026")
        self._ensure_environment(
            self.project,
            self._run_preview,
            lambda: self._show_status("Setting up this project's own Python. This only happens once\u2026"),
        )

    def _run_preview(self, environment, problem: str) -> None:
        if environment is None:
            self._set_busy(False)
            self._show_status(problem or "Nothing was installed.", Colors.CORAL)
            return
        self._environment = environment
        self._show_status("Working out what will be installed\u2026")
        requirement = f"{self._info.name}=={self._info.version}"
        self._command = Command(
            str(environment.python),
            packages.preview_arguments(requirement),
            clean_environment(),
            self.project,
            parent=self,
        )
        self._command.finished.connect(self._previewed)
        self._command.start()

    def _previewed(self, code: int, output: str) -> None:
        self._set_busy(False)
        self._preview = packages.parse_preview(output) if code == 0 else []
        if not self._preview:
            last = output.strip().splitlines()[-1] if output.strip() else ""
            self._show_status(f"pip couldn't prepare the install. {last}".strip(), Colors.CORAL)
            return
        listed = ", ".join(f"{name} {version}" for name, version in self._preview)
        self.preview_label.setText(f"Python Canvas will install: {listed}")
        self.preview_label.show()
        self.install_button.setText(f"Install {self._info.name}")
        self._show_status("")

    # -- 3. Install -----------------------------------------------------------------------------

    def install(self) -> None:
        info = self._info
        requirement = f"{info.name}=={info.version}"
        self._start_pip(
            packages.install_arguments(requirement),
            lambda: (
                packages.record_requirement(self.project, info.name, info.version),
                f"Installed {info.name} {info.version} and added it to requirements.txt.",
            )[1],
            f"Installing {info.name}\u2026",
        )

    def install_requirements(self) -> None:
        self._set_busy(True)
        self._ensure_environment(
            self.project,
            lambda environment, problem: self._requirements_ready(environment, problem),
            lambda: self._show_status("Setting up this project's own Python. This only happens once\u2026"),
        )

    def _requirements_ready(self, environment, problem: str) -> None:
        if environment is None:
            self._set_busy(False)
            self._show_status(problem or "Nothing was installed.", Colors.CORAL)
            return
        self._environment = environment
        self._start_pip(
            packages.install_requirements_arguments(self.project),
            lambda: "Installed everything listed in requirements.txt.",
            "Installing the packages in requirements.txt\u2026",
        )

    def _start_pip(self, arguments: list[str], on_success: Callable[[], str], message: str) -> None:
        self._set_busy(True)
        self._show_status(message)
        self.log.clear()
        self.log.show()
        environment = self._environment
        self._command = Command(str(environment.python), arguments, clean_environment(), self.project, parent=self)
        self._command.output.connect(self._append_log)
        self._command.finished.connect(lambda code, output: self._installed(code, on_success))
        self._command.start()

    def _append_log(self, text: str) -> None:
        self.log.moveCursor(self.log.textCursor().MoveOperation.End)
        self.log.insertPlainText(text)
        self.log.ensureCursorVisible()

    def _installed(self, code: int, on_success: Callable[[], str]) -> None:
        self._set_busy(False)
        self._preview = []
        self.install_button.setText("Install\u2026")
        self.preview_label.hide()
        if code == 0:
            self._show_status(on_success(), Colors.GREEN)
            self.packages_changed.emit()
        else:
            self._show_status("The install didn't work. The details from pip are above.", Colors.CORAL)
        self.refresh_installed()

    def done(self, result: int) -> None:  # noqa: N802 (Qt naming)
        if self._command is not None and self._command.is_running():
            self._command.stop()
        super().done(result)
