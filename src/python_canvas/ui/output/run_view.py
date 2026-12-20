"""One run in the output card: its header, output, input box and (when
something went wrong) the explanation bubble."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from python_canvas.theme import Colors, ui_font
from python_canvas.ui import icons
from python_canvas.ui.output.transcript import Transcript
from python_canvas.ui.widgets import PaintedButton

# Run states
SETTING_UP = "setting-up"
RUNNING = "running"
FINISHED = "finished"
FAILED = "failed"  # stopped by an error
STOPPED = "stopped"  # stopped by the learner
PROBLEM = "problem"  # couldn't run at all
CANCELLED = "cancelled"

_PILL_STYLES = {
    SETTING_UP: ("rgba(139, 128, 255, 40)", Colors.VIOLET_SOFT),
    RUNNING: ("rgba(139, 128, 255, 40)", Colors.VIOLET_SOFT),
    FINISHED: ("rgba(60, 201, 143, 36)", "#6FE0B2"),
    FAILED: ("rgba(255, 122, 89, 38)", Colors.CORAL_SOFT),
    STOPPED: ("rgba(255, 255, 255, 18)", Colors.TEXT_SOFT),
    PROBLEM: ("rgba(255, 122, 89, 38)", Colors.CORAL_SOFT),
    CANCELLED: ("rgba(255, 255, 255, 18)", Colors.TEXT_SOFT),
}


def time_ago(started: float, now: float | None = None) -> str:
    """A friendly relative time such as "just now" or "3 min ago"."""
    seconds = max(0.0, (now if now is not None else time.time()) - started)
    if seconds < 45:
        return "just now"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{max(minutes, 1)} min ago"
    hours = round(seconds / 3600)
    if hours < 24:
        return f"{hours} hr ago"
    days = round(seconds / 86400)
    return f"{days} day ago" if days == 1 else f"{days} days ago"


class InputBar(QWidget):
    """Where the learner types answers for ``input()``."""

    submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(6)
        self.hint = QLabel("Your program is waiting for you to type something.", self)
        self.hint.setFont(ui_font(12))
        self.hint.setStyleSheet(f"color: {Colors.VIOLET_SOFT};")
        self.hint.setVisible(False)
        layout.addWidget(self.hint)
        self.field = QLineEdit(self)
        self.field.setPlaceholderText("Type here and press Enter")
        self.field.setFont(ui_font(14))
        self.field.returnPressed.connect(self._submit)
        layout.addWidget(self.field)
        self._waiting = False
        self._apply_style()

    def _submit(self) -> None:
        text = self.field.text()
        self.field.clear()
        self.set_waiting(False)
        self.submitted.emit(text)

    def set_waiting(self, waiting: bool) -> None:
        """Light the box up while the program is waiting for an answer."""
        self._waiting = waiting
        self.hint.setVisible(waiting)
        self._apply_style()
        if waiting:
            self.field.setFocus(Qt.FocusReason.OtherFocusReason)

    @property
    def waiting(self) -> bool:
        return self._waiting

    def _apply_style(self) -> None:
        if self._waiting:
            self.field.setStyleSheet(f"QLineEdit {{ border: 1px solid {Colors.VIOLET}; background-color: #15141F; }}")
        else:
            self.field.setStyleSheet("")


class RunView(QWidget):
    """Everything about one run of a program."""

    input_submitted = Signal(str)

    def __init__(self, number: int, script: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.number = number
        self.script = script
        self.project: Path | None = None
        self.started = time.time()
        self.state = SETTING_UP
        self.detail = ""
        #: The explanation shown for the error that stopped this run, if any.
        self.explanation = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(2, 6, 2, 10)
        header.setSpacing(9)
        self.pill = QLabel(f"Run {number}", self)
        self.pill.setFont(ui_font(13, QFont.Weight.Medium))
        header.addWidget(self.pill)
        self.status_label = QLabel(self)
        self.status_label.setFont(ui_font(13))
        self.status_label.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
        header.addWidget(self.status_label, 1)
        layout.addLayout(header)

        self.well = QFrame(self)
        self.well.setObjectName("outputWell")
        self.well.setStyleSheet(
            f"#outputWell {{ background-color: {Colors.WELL}; border: 1px solid rgba(255, 255, 255, 10);"
            " border-radius: 16px; }"
        )
        self.well.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        well_layout = QVBoxLayout(self.well)
        well_layout.setContentsMargins(16, 12, 10, 12)
        self.transcript = Transcript(self.well)
        well_layout.addWidget(self.transcript)
        layout.addWidget(self.well)

        self.input_bar = InputBar(self)
        self.input_bar.submitted.connect(self._on_input)
        self.input_bar.setVisible(False)
        layout.addWidget(self.input_bar)

        #: Explanations of errors are added here.
        self.extras = QVBoxLayout()
        self.extras.setContentsMargins(0, 0, 0, 0)
        self.extras.setSpacing(0)
        layout.addLayout(self.extras)

        self.set_state(SETTING_UP)

    # -- State ---------------------------------------------------------------------

    def set_state(self, state: str, detail: str = "") -> None:
        self.state = state
        self.detail = detail
        background, color = _PILL_STYLES.get(state, _PILL_STYLES[RUNNING])
        self.pill.setStyleSheet(
            f"background-color: {background}; color: {color}; border-radius: 11px; padding: 2px 10px;"
        )
        self.input_bar.setVisible(state == RUNNING)
        if state != RUNNING:
            self.input_bar.set_waiting(False)
        self.refresh_status()

    def status_text(self) -> str:
        texts = {
            SETTING_UP: "setting up this project\u2026",
            RUNNING: "running\u2026",
            FINISHED: "finished",
            FAILED: "stopped with an error",
            STOPPED: "stopped",
            PROBLEM: "couldn't run",
            CANCELLED: "cancelled",
        }
        return self.detail or texts.get(self.state, "")

    def refresh_status(self) -> None:
        self.status_label.setText(f"{time_ago(self.started)} \u00b7 {self.status_text()}")

    @property
    def is_active(self) -> bool:
        return self.state in (SETTING_UP, RUNNING)

    # -- Output --------------------------------------------------------------------------

    def append_output(self, text: str, stream: str) -> None:
        self.transcript.append(text, stream)

    def show_prompt(self, prompt: str) -> None:
        if prompt:
            self.transcript.append_prompt(prompt)
        self.transcript.flush()
        self.input_bar.set_waiting(True)

    def _on_input(self, text: str) -> None:
        self.transcript.append_input(text)
        self.input_submitted.emit(text)

    def add_note(self, text: str) -> None:
        self.transcript.append_note(text)

    def add_extra(self, widget: QWidget, space_above: int = 0) -> None:
        if space_above:
            self.extras.addSpacing(space_above)
        self.extras.addWidget(widget)
        if self.isVisible():
            widget.show()  # otherwise Qt would show it a moment later

    def clear_extras(self) -> None:
        while self.extras.count():
            item = self.extras.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()


class RunSummaryRow(PaintedButton):
    """A collapsed earlier run: a tick or cross, "Run 2" and how it ended."""

    def __init__(self, view: RunView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.view = view
        self._bold = ui_font(13, QFont.Weight.Medium)
        self._font = ui_font(13)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(f"Show the output of run {view.number}")

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, 40)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#232230" if self.hovered else Colors.SURFACE_LOW))
        painter.drawRoundedRect(rect, 14, 14)
        state = self.view.state
        icon_name, icon_color = {
            FINISHED: ("check", Colors.GREEN),
            FAILED: ("cross", Colors.CORAL),
            PROBLEM: ("cross", Colors.CORAL),
        }.get(state, ("stop", Colors.TEXT_FAINT))
        size = 14 if icon_name != "stop" else 10
        pixmap = icons.pixmap(icon_name, icon_color, size, self.devicePixelRatioF())
        painter.drawPixmap(QPointF(14 + (14 - size) / 2, rect.center().y() - size / 2), pixmap)
        x = 14 + 14 + 10
        title = f"Run {self.view.number}"
        painter.setFont(self._bold)
        painter.setPen(QColor(Colors.TEXT_SOFT))
        title_width = QFontMetrics(self._bold).horizontalAdvance(title)
        painter.drawText(QRectF(x, 0, title_width + 2, rect.height()), Qt.AlignmentFlag.AlignVCenter, title)
        x += title_width + 9
        painter.setFont(self._font)
        painter.setPen(QColor(Colors.TEXT_MUTED))
        detail = f"{self.view.status_text()} \u00b7 {time_ago(self.view.started)}"
        detail = QFontMetrics(self._font).elidedText(detail, Qt.TextElideMode.ElideRight, int(rect.width() - x - 12))
        painter.drawText(QRectF(x, 0, rect.width() - x, rect.height()), Qt.AlignmentFlag.AlignVCenter, detail)
        painter.end()
