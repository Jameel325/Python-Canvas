"""The AI hint panel, shown in the output card after pressing "Ask AI".

Before anything is sent, the panel shows exactly the text that will go to
the AI provider. Nothing leaves the computer until the learner presses
Send. The first answer is a hint; the full fix only comes when the learner
asks for it with "Show me the fix".
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from python_canvas.core import ai
from python_canvas.theme import Colors, code_font, ui_font
from python_canvas.ui.background import BackgroundTask

_BOX_STYLE = (
    f"background-color: {Colors.WELL}; border: 1px solid rgba(255, 255, 255, 15); border-radius: 12px;"
    f" padding: 8px; color: {Colors.OUTPUT_TEXT};"
)


class AiPanel(QWidget):
    back_requested = Signal()

    def __init__(
        self,
        settings: Callable[[], ai.AiSettings],
        api_key: Callable[[str], str | None],
        ask: Callable | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._api_key = api_key
        self._ask = ask
        self._messages: list[dict[str, str]] = []
        self._task: BackgroundTask | None = None
        self._answers: list[str] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 8, 18, 18)
        layout.setSpacing(10)
        header = QHBoxLayout()
        title = QLabel("AI hint")
        title.setFont(ui_font(16, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {Colors.TEXT_STRONG};")
        header.addWidget(title)
        header.addStretch(1)
        back = QPushButton("Back to output")
        back.clicked.connect(self.back_requested)
        header.addWidget(back)
        layout.addLayout(header)

        self.sending_to = QLabel("")
        self.sending_to.setWordWrap(True)
        self.sending_to.setFont(ui_font(13))
        self.sending_to.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
        layout.addWidget(self.sending_to)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(code_font(12))
        self.preview.setStyleSheet(f"QPlainTextEdit {{ {_BOX_STYLE} }}")
        layout.addWidget(self.preview, 2)

        buttons = QHBoxLayout()
        self.send_button = QPushButton("Send")
        self.send_button.setProperty("accent", True)
        self.send_button.clicked.connect(self.send)
        buttons.addWidget(self.send_button)
        self.fix_button = QPushButton("Show me the fix")
        self.fix_button.clicked.connect(self.ask_for_fix)
        self.fix_button.hide()
        buttons.addWidget(self.fix_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setFont(ui_font(13))
        layout.addWidget(self.status)
        self.answer = QTextBrowser()
        self.answer.setOpenExternalLinks(True)
        self.answer.setFont(ui_font(14))
        self.answer.setStyleSheet(f"QTextBrowser {{ {_BOX_STYLE} color: {Colors.TEXT}; }}")
        self.answer.hide()
        layout.addWidget(self.answer, 3)

    # -- Starting ---------------------------------------------------------------------------

    def start(self, file_name: str, code: str, error: str) -> None:
        """Prepare a question about *file_name* and its *error*; nothing is sent yet."""
        settings = self._settings()
        self._messages = [{"role": "user", "content": ai.first_question(file_name, code, error)}]
        self._answers = []
        self.sending_to.setText(f"Pressing Send sends exactly this to {settings.provider_name}, and nothing else:")
        self.preview.setPlainText(self._messages[0]["content"])
        self.preview.show()
        self.send_button.show()
        self.send_button.setEnabled(True)
        self.fix_button.hide()
        self.answer.clear()
        self.answer.hide()
        self._set_status("")

    @property
    def question(self) -> str:
        return self._messages[0]["content"] if self._messages else ""

    # -- Asking -----------------------------------------------------------------------------

    def send(self) -> None:
        self.send_button.setEnabled(False)
        self._request("Asking for a hint\u2026", self._got_hint)

    def ask_for_fix(self) -> None:
        self.fix_button.setEnabled(False)
        self._messages.append({"role": "user", "content": ai.FIX_REQUEST})
        self._request("Asking for the fix\u2026", self._got_fix)

    def _request(self, message: str, done: Callable[[str], None]) -> None:
        settings = self._settings()
        key = self._api_key(settings.provider)
        messages = list(self._messages)
        asker = self._ask or ai.ask
        self._set_status(message)
        self._task = BackgroundTask(lambda: asker(settings, key, messages), self)
        self._task.finished.connect(lambda reply, error: self._answered(reply, error, done))
        self._task.start()

    def _answered(self, reply: str | None, error: Exception | None, done: Callable[[str], None]) -> None:
        self._task = None
        if error is not None or not reply:
            self._set_status(str(error) if error else "No answer arrived.", Colors.CORAL)
            self.send_button.setEnabled(True)
            self.fix_button.setEnabled(True)
            if self._messages and self._messages[-1]["content"] == ai.FIX_REQUEST:
                self._messages.pop()
            return
        self._set_status("")
        self._messages.append({"role": "assistant", "content": reply})
        done(reply)

    def _got_hint(self, reply: str) -> None:
        self._answers = [reply]
        self.preview.hide()
        self.send_button.hide()
        self.sending_to.setText("Here's a hint. Try fixing it yourself first; the fix is there if you need it.")
        self._show_answers()
        self.fix_button.setEnabled(True)
        self.fix_button.show()

    def _got_fix(self, reply: str) -> None:
        self._answers.append(reply)
        self.fix_button.hide()
        self._show_answers()

    def _show_answers(self) -> None:
        self.answer.setMarkdown("\n\n---\n\n".join(self._answers))
        self.answer.show()

    def _set_status(self, text: str, color: str = Colors.TEXT_MUTED) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        self.status.setVisible(bool(text))
