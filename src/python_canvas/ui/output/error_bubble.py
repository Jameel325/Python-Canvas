"""The speech-bubble card that explains an error in plain English."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from python_canvas.errors.explain import Explanation
from python_canvas.theme import CODE_FAMILY, Colors, code_font, ui_font
from python_canvas.ui import icons
from python_canvas.ui.output.rich_text import RichText, code_html

POINTER = 8  # height of the little triangle that points at the output


class IconTile(QWidget):
    """The rounded tile with a light bulb next to the title."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(32, 32)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Colors.SURFACE))
        painter.drawRoundedRect(QRectF(self.rect()), 11, 11)
        bulb = icons.pixmap("bulb", Colors.CORAL, 17, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(7.5, 7.5), bulb)
        painter.end()


class ErrorBubble(QWidget):
    """Shows an :class:`Explanation`: what went wrong, why, and how to fix it,
    next to Python's own message."""

    show_line_requested = Signal(object)  # the Explanation
    install_requested = Signal(str)  # a package name
    ask_ai_requested = Signal(object)  # the Explanation

    def __init__(
        self, explanation: Explanation, script: Path, show_ask_ai: bool = False, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.explanation = explanation
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, POINTER + 18, 18, 16)
        layout.setSpacing(0)

        title_row = QHBoxLayout()
        title_row.setSpacing(11)
        title_row.addWidget(IconTile(self), 0, Qt.AlignmentFlag.AlignTop)
        self.title = QLabel(_keep_last_words_together(explanation.title), self)
        self.title.setWordWrap(True)
        self.title.setFont(ui_font(17, QFont.Weight.Bold))
        self.title.setStyleSheet(f"color: {Colors.BUBBLE_TITLE};")
        self.title.setMinimumHeight(32)
        title_row.addWidget(self.title, 1)
        layout.addLayout(title_row)
        layout.addSpacing(10)

        self.body = RichText(
            ui_font(14), Colors.BUBBLE_TEXT, 23, Colors.INLINE_CODE_TEXT, Colors.INLINE_CODE_BG, 13, self
        )
        self.body.set_markup(explanation.body)
        layout.addWidget(self.body)

        self.fix_box: QFrame | None = None
        if explanation.fix:
            layout.addSpacing(12)
            self.fix_box = QFrame(self)
            self.fix_box.setObjectName("fixBox")
            self.fix_box.setStyleSheet(
                f"#fixBox {{ background-color: {Colors.WELL}; border: 1px solid rgba(255, 120, 110, 46);"
                " border-radius: 12px; }"
            )
            fix_layout = QVBoxLayout(self.fix_box)
            fix_layout.setContentsMargins(14, 11, 14, 11)
            self.fix_label = QLabel(code_html(explanation.fix), self.fix_box)
            self.fix_label.setFont(code_font(14))
            self.fix_label.setTextFormat(Qt.TextFormat.RichText)
            self.fix_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            fix_layout.addWidget(self.fix_label)
            layout.addWidget(self.fix_box)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.install_button: QPushButton | None = None
        if explanation.install_package:
            layout.addSpacing(14)
            self.install_button = QPushButton(f"Install {explanation.install_package}", self)
            self.install_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.install_button.setFont(ui_font(14, QFont.Weight.Medium))
            self.install_button.setProperty("danger", True)
            self.install_button.clicked.connect(lambda: self.install_requested.emit(explanation.install_package))
            footer.addWidget(self.install_button)
        self.show_line_button: QPushButton | None = None
        if explanation.line is not None and explanation.file is not None:
            if self.install_button is None:
                layout.addSpacing(14)
            self.show_line_button = QPushButton(self._show_line_text(script), self)
            self.show_line_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.show_line_button.setFont(ui_font(14, QFont.Weight.Medium))
            self.show_line_button.setStyleSheet(
                "QPushButton { background-color: rgba(255, 95, 126, 31); color: #FF8FA3;"
                " border: 1px solid rgba(255, 95, 126, 72); border-radius: 18px; padding: 8px 15px; }"
                "QPushButton:hover { background-color: rgba(255, 95, 126, 52); color: #FFB3C0; }"
            )
            self.show_line_button.clicked.connect(lambda: self.show_line_requested.emit(self.explanation))
            footer.addWidget(self.show_line_button)
        self.ask_ai_button: QPushButton | None = None
        if show_ask_ai:
            if self.install_button is None and self.show_line_button is None:
                layout.addSpacing(14)
            self.ask_ai_button = QPushButton("Ask AI", self)
            self.ask_ai_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.ask_ai_button.setFont(ui_font(14, QFont.Weight.Medium))
            self.ask_ai_button.setToolTip("Ask your AI provider for a hint. You'll see what is sent first.")
            self.ask_ai_button.clicked.connect(lambda: self.ask_ai_requested.emit(self.explanation))
            footer.addWidget(self.ask_ai_button)
        footer.addStretch(1)
        self.alternative: RichText | None = None
        if explanation.alternative:
            self.alternative = RichText(
                ui_font(13), Colors.BUBBLE_ALT, 22, Colors.INLINE_CODE_TEXT, Colors.INLINE_CODE_BG, 13, self
            )
            self.alternative.set_markup(explanation.alternative)
            self.alternative.setMaximumWidth(220)
            footer.addWidget(self.alternative, 0, Qt.AlignmentFlag.AlignVCenter)
        if footer.count() > 1:
            if self.show_line_button is None:
                layout.addSpacing(12)
            layout.addLayout(footer)

        layout.addSpacing(12)
        says = QLabel(self)
        says.setWordWrap(True)
        says.setTextFormat(Qt.TextFormat.RichText)
        says.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        says.setFont(ui_font(12))
        says.setText(
            f'<span style="color:{Colors.BUBBLE_FOOT};">Python says: </span>'
            f"<span style=\"color:{Colors.BUBBLE_FOOT_CODE}; font-family:'{CODE_FAMILY}';\">"
            f"{_escape(explanation.python_says)}</span>"
        )
        self.python_says = says
        layout.addWidget(says)

    def _show_line_text(self, script: Path) -> str:
        explanation = self.explanation
        where = f"Show line {explanation.line}"
        if explanation.file is not None and Path(explanation.file) != script:
            where += f" in {Path(explanation.file).name}"
        return where + " \u2192"

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(300, self.layout().sizeHint().height())

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(0.5, POINTER + 0.5, -0.5, -0.5)
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 122, 89, 38))
        gradient.setColorAt(1.0, QColor(255, 95, 126, 23))
        shape = QPainterPath()
        shape.addRoundedRect(body, 20, 20)
        # The pointer: a small rounded diamond poking out of the top edge.
        pointer = QPainterPath()
        center = QPointF(38, POINTER + 1)
        pointer.moveTo(center.x() - 9, center.y())
        pointer.lineTo(center.x(), center.y() - POINTER)
        pointer.lineTo(center.x() + 9, center.y())
        pointer.closeSubpath()
        painter.fillPath(pointer, QColor(Colors.BUBBLE_POINTER))
        painter.fillPath(shape, QColor(Colors.CARD))
        painter.fillPath(shape, gradient)
        painter.setPen(QPen(Colors.BUBBLE_EDGE, 1))
        painter.drawPath(shape)
        painter.end()


def _keep_last_words_together(title: str) -> str:
    """Join the last two words with a non-breaking space so a wrapped title
    never ends with a single short word on its own line."""
    head, space, tail = title.rpartition(" ")
    return f"{head}\u00a0{tail}" if space and len(tail) <= 6 else title


def _escape(text: str) -> str:
    import html

    return html.escape(text).replace("\n", "<br>")
