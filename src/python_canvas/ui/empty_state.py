"""A calm, centred message shown when a card has nothing to show yet."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from python_canvas.resources import logo_svg, render_svg
from python_canvas.theme import Colors, ui_font
from python_canvas.ui import icons


class EmptyState(QWidget):
    """An icon, a title, a sentence of guidance and optional buttons."""

    def __init__(
        self,
        title: str,
        message: str = "",
        icon_name: str | None = None,
        show_logo: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._show_logo = show_logo
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 40)
        layout.setSpacing(0)
        layout.addStretch(1)

        self._picture = QLabel(self)
        self._picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._picture, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(16)

        self.title_label = QLabel(title, self)
        self.title_label.setFont(ui_font(16, QFont.Weight.Medium))
        self.title_label.setStyleSheet(f"color: {Colors.TEXT_SOFT};")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        self.message_label = QLabel(message, self)
        self.message_label.setFont(ui_font(13))
        self.message_label.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)
        self.message_label.setVisible(bool(message))
        layout.addSpacing(6)
        layout.addWidget(self.message_label)

        self._buttons = QVBoxLayout()
        self._buttons.setSpacing(8)
        layout.addSpacing(18)
        layout.addLayout(self._buttons)
        layout.addStretch(2)

    def add_button(self, text: str, accent: bool = False) -> QPushButton:
        button = QPushButton(text, self)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if accent:
            button.setProperty("accent", True)
        self._buttons.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        return button

    def set_text(self, title: str, message: str = "") -> None:
        self.title_label.setText(title)
        self.message_label.setText(message)
        self.message_label.setVisible(bool(message))

    def showEvent(self, event) -> None:  # noqa: N802
        ratio = self.devicePixelRatioF()
        if self._show_logo:
            self._picture.setPixmap(render_svg(logo_svg(), QSize(56, 56), ratio))
        elif self._icon_name:
            self._picture.setPixmap(icons.pixmap(self._icon_name, Colors.TEXT_FAINT, 34, ratio))
        self._picture.setVisible(self._show_logo or bool(self._icon_name))
        super().showEvent(event)
