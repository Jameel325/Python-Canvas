"""Small dialogs: asking for a name, confirming a delete, showing a problem.

Each dialog checks its input while the learner types, so mistakes are
explained before anything happens instead of after.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from python_canvas.theme import Colors, ui_font


class _Dialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(24, 22, 24, 20)
        self._layout.setSpacing(0)
        heading = QLabel(title, self)
        heading.setFont(ui_font(17, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {Colors.TEXT_STRONG};")
        self._layout.addWidget(heading)
        self._layout.addSpacing(10)

    def _add_text(self, text: str, color: str = Colors.TEXT_MUTED, size: int = 13) -> QLabel:
        label = QLabel(text, self)
        label.setFont(ui_font(size))
        label.setStyleSheet(f"color: {color};")
        label.setWordWrap(True)
        self._layout.addWidget(label)
        return label

    def _add_buttons(self, confirm_text: str, danger: bool = False) -> tuple[QPushButton, QPushButton]:
        self._layout.addSpacing(20)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel", self)
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        confirm = QPushButton(confirm_text, self)
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.setProperty("danger" if danger else "accent", True)
        confirm.setDefault(True)
        confirm.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addSpacing(8)
        row.addWidget(confirm)
        self._layout.addLayout(row)
        return confirm, cancel


class NameDialog(_Dialog):
    """Asks for a file or folder name and checks it as it is typed."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        initial: str = "",
        hint: str = "",
        confirm_text: str = "Create",
        validator: Callable[[str], str | None] | None = None,
        select_stem: bool = True,
    ) -> None:
        super().__init__(parent, title)
        self._validator = validator
        if hint:
            self._add_text(hint)
            self._layout.addSpacing(12)
        self.field = QLineEdit(initial, self)
        self.field.setFont(ui_font(14))
        self._layout.addWidget(self.field)
        self._layout.addSpacing(8)
        self.problem = self._add_text("", Colors.CORAL, 12)
        self.problem.setMinimumHeight(18)
        self.confirm_button, _ = self._add_buttons(confirm_text)
        self.field.textChanged.connect(self._check)
        stem_length = initial.rfind(".") if select_stem and initial.rfind(".") > 0 else len(initial)
        self.field.setSelection(0, stem_length)
        self.field.setFocus()
        self._check(initial)

    def _check(self, text: str) -> None:
        problem = self._validator(text) if self._validator else None
        self.problem.setText(problem or "")
        self.confirm_button.setEnabled(problem is None)

    def value(self) -> str:
        return self.field.text().strip()


class ConfirmDialog(_Dialog):
    """Asks the learner to confirm an action, such as moving a file to the Recycle Bin."""

    def __init__(
        self, parent: QWidget | None, title: str, message: str, confirm_text: str, danger: bool = True
    ) -> None:
        super().__init__(parent, title)
        self._add_text(message, Colors.TEXT_SOFT, 14)
        self.confirm_button, self.cancel_button = self._add_buttons(confirm_text, danger)


class MessageDialog(_Dialog):
    """Shows a short message with a single button."""

    def __init__(self, parent: QWidget | None, title: str, message: str) -> None:
        super().__init__(parent, title)
        self._add_text(message, Colors.TEXT_SOFT, 14)
        self._layout.addSpacing(20)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = QPushButton("OK", self)
        ok.setProperty("accent", True)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        self._layout.addLayout(row)


# Simple functions used by the rest of the app. Tests replace these so they
# never have to click through a real dialog.


def ask_name(
    parent: QWidget | None,
    title: str,
    initial: str = "",
    hint: str = "",
    confirm_text: str = "Create",
    validator: Callable[[str], str | None] | None = None,
) -> str | None:
    dialog = NameDialog(parent, title, initial, hint, confirm_text, validator)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.value()
    return None


def confirm(parent: QWidget | None, title: str, message: str, confirm_text: str, danger: bool = True) -> bool:
    dialog = ConfirmDialog(parent, title, message, confirm_text, danger)
    return dialog.exec() == QDialog.DialogCode.Accepted


def show_problem(parent: QWidget | None, title: str, message: str) -> None:
    MessageDialog(parent, title, message).exec()
