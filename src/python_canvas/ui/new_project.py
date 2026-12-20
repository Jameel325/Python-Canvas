"""The New project window: pick a starter template, a name and a place."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from python_canvas.core.files import validate_name
from python_canvas.core.templates import TEMPLATES, Template
from python_canvas.theme import Colors, ui_font

_CHOICE_STYLE = f"""
QPushButton {{
    text-align: left;
    padding: 12px 16px;
    border-radius: 14px;
    background-color: {Colors.SURFACE_LOW};
    border: 1px solid rgba(255, 255, 255, 14);
    color: {Colors.TEXT_SOFT};
}}
QPushButton:checked {{
    background-color: rgba(122, 111, 240, 43);
    border: 1px solid {Colors.VIOLET};
    color: {Colors.TEXT};
}}
"""


def default_location() -> Path:
    return Path.home() / "Python Canvas Projects"


def unique_project_name(location: Path, stem: str = "my-project") -> str:
    name, number = stem, 2
    while (location / name).exists():
        name = f"{stem}-{number}"
        number += 1
    return name


class NewProjectDialog(QDialog):
    """Asks for a template, a project name and where to put the project."""

    def __init__(self, parent: QWidget | None, location: Path | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New project")
        self.setMinimumWidth(500)
        self.location = location or default_location()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        heading = QLabel("New project")
        heading.setFont(ui_font(18, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {Colors.TEXT_STRONG};")
        layout.addWidget(heading)

        self.choices = QButtonGroup(self)
        self.templates: dict[QPushButton, Template] = {}
        for template in TEMPLATES:
            button = QPushButton(f"{template.title}\n{template.description}")
            button.setCheckable(True)
            button.setFont(ui_font(13))
            button.setStyleSheet(_CHOICE_STYLE)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.choices.addButton(button)
            self.templates[button] = template
            layout.addWidget(button)
        self.choices.buttons()[0].setChecked(True)

        layout.addSpacing(6)
        layout.addWidget(self._caption("Name"))
        self.name_field = QLineEdit(unique_project_name(self.location))
        self.name_field.textChanged.connect(self._check)
        layout.addWidget(self.name_field)
        layout.addWidget(self._caption("Location"))
        place = QHBoxLayout()
        self.location_label = QLabel(str(self.location))
        self.location_label.setStyleSheet(f"color: {Colors.TEXT_SOFT};")
        self.location_label.setWordWrap(True)
        place.addWidget(self.location_label, 1)
        change = QPushButton("Change\u2026")
        change.clicked.connect(self._choose_location)
        place.addWidget(change)
        layout.addLayout(place)
        self.problem = QLabel("")
        self.problem.setStyleSheet(f"color: {Colors.CORAL};")
        layout.addWidget(self.problem)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.create_button = QPushButton("Create project")
        self.create_button.setProperty("accent", True)
        self.create_button.setDefault(True)
        self.create_button.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.create_button)
        layout.addLayout(buttons)
        self._check()

    @staticmethod
    def _caption(text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(ui_font(12, QFont.Weight.Medium))
        label.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
        return label

    def _choose_location(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Where should the project go?", str(self.location))
        if folder:
            self.location = Path(folder)
            self.location_label.setText(folder)
            self._check()

    def _check(self) -> None:
        name = self.name_field.text().strip()
        problem = validate_name(name)
        if problem is None and (self.location / name).exists():
            problem = "There is already a folder with that name there."
        self.problem.setText(problem or "")
        self.create_button.setEnabled(problem is None)

    def choice(self) -> tuple[Template, Path, str]:
        template = self.templates[self.choices.checkedButton()]
        return template, self.location, self.name_field.text().strip()


def ask_new_project(parent: QWidget | None, location: Path | None = None) -> tuple[Template, Path, str] | None:
    dialog = NewProjectDialog(parent, location)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.choice()
    return None
