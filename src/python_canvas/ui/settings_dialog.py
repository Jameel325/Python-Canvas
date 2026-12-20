"""The Settings window: AI hints, updates and information about the app."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from python_canvas import REPOSITORY, __version__
from python_canvas.core import secrets, updates
from python_canvas.core.ai import ANTHROPIC, OPENAI_COMPATIBLE, AiSettings
from python_canvas.settings import AppSettings
from python_canvas.theme import Colors, ui_font
from python_canvas.ui.background import BackgroundTask


def _text(text: str, size: int = 13, color: str = Colors.TEXT_MUTED, weight=QFont.Weight.Normal) -> QLabel:
    label = QLabel(text)
    label.setFont(ui_font(size, weight))
    label.setStyleSheet(f"color: {color};")
    label.setWordWrap(True)
    return label


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background-color: rgba(255, 255, 255, 18);")
    return line


def _form(parent: QWidget) -> QFormLayout:
    """A two-column form for one provider's details, indented under its choice."""
    form = QFormLayout(parent)
    form.setContentsMargins(24, 2, 0, 2)
    form.setHorizontalSpacing(12)
    form.setVerticalSpacing(8)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return form


def _field_label(text: str, field: QWidget) -> QLabel:
    label = _text(text, 12)
    label.setWordWrap(False)
    label.setMinimumWidth(100)  # the same for both providers, so switching doesn't move the fields
    label.setFixedHeight(field.sizeHint().height())  # keeps the text level with the field's
    return label


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        settings: AppSettings,
        check_for_updates: Callable[[], updates.UpdateInfo] | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self._check_for_updates = check_for_updates
        self._task: BackgroundTask | None = None
        current = settings.ai
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(_text("Settings", 18, Colors.TEXT_STRONG, QFont.Weight.Bold))

        # -- AI hints -------------------------------------------------------------
        layout.addWidget(_text("AI hints", 14, Colors.TEXT, QFont.Weight.Medium))
        self.ai_enabled = QCheckBox("Turn on AI hints")
        self.ai_enabled.setChecked(current.enabled)
        layout.addWidget(self.ai_enabled)
        layout.addWidget(
            _text(
                "When your code stops with an error, you can ask an AI for a hint. Nothing is sent until you press "
                "Ask AI, and then only the open file and its error, to the provider you choose here. Hints come "
                "first; the full fix only when you ask for it."
            )
        )
        self.ai_options = QWidget()
        options = QVBoxLayout(self.ai_options)
        options.setContentsMargins(0, 4, 0, 0)
        options.setSpacing(8)
        self.use_anthropic = QRadioButton("Claude (Anthropic), with your own API key")
        self.use_openai = QRadioButton("Another AI server (OpenAI-compatible, such as a local Ollama)")
        group = QButtonGroup(self)
        group.addButton(self.use_anthropic)
        group.addButton(self.use_openai)
        (self.use_anthropic if current.provider == ANTHROPIC else self.use_openai).setChecked(True)
        options.addWidget(self.use_anthropic)

        self.anthropic_box = QWidget()
        anthropic = _form(self.anthropic_box)
        self.anthropic_key = self._key_field(ANTHROPIC, "Paste your key from console.anthropic.com")
        self.anthropic_model = QLineEdit(current.anthropic_model)
        anthropic.addRow(_field_label("API key", self.anthropic_key), self.anthropic_key)
        anthropic.addRow(_field_label("Model", self.anthropic_model), self.anthropic_model)
        options.addWidget(self.anthropic_box)

        options.addWidget(self.use_openai)
        self.openai_box = QWidget()
        openai = _form(self.openai_box)
        self.openai_url = QLineEdit(current.openai_url)
        self.openai_model = QLineEdit(current.openai_model)
        self.openai_key = self._key_field(OPENAI_COMPATIBLE, "Only if the server needs one")
        openai.addRow(_field_label("Server address", self.openai_url), self.openai_url)
        openai.addRow(_field_label("Model", self.openai_model), self.openai_model)
        openai.addRow(_field_label("API key", self.openai_key), self.openai_key)
        options.addWidget(self.openai_box)

        self.store_note = _text(
            "Keys are kept in your system's secure password store, never in a file.", 12, Colors.TEXT_FAINT
        )
        if not secrets.store_available():
            self.store_note.setText(
                "This computer has no secure password store, so an API key can't be saved. "
                "A local AI server that needs no key still works."
            )
            self.store_note.setStyleSheet(f"color: {Colors.CORAL_SOFT};")
        options.addWidget(self.store_note)
        layout.addWidget(self.ai_options)

        # -- Updates -----------------------------------------------------------------
        layout.addSpacing(4)
        layout.addWidget(_divider())
        layout.addWidget(_text("Updates", 14, Colors.TEXT, QFont.Weight.Medium))
        row = QHBoxLayout()
        row.addWidget(_text(f"You have Python Canvas {__version__}."), 1)
        self.check_button = QPushButton("Check for updates")
        self.check_button.clicked.connect(self.check_updates)
        row.addWidget(self.check_button)
        layout.addLayout(row)
        self.update_result = _text("", 13)
        self.update_result.setTextFormat(Qt.TextFormat.RichText)
        self.update_result.setOpenExternalLinks(True)
        self.update_result.hide()
        layout.addWidget(self.update_result)

        # -- About -------------------------------------------------------------------
        layout.addWidget(_divider())
        about = _text(
            "Python Canvas is free and open source under the GNU General Public License v3. "
            f'<a style="color:{Colors.VIOLET_SOFT}" href="https://github.com/{REPOSITORY}">Source code on GitHub</a>',
            12,
            Colors.TEXT_FAINT,
        )
        about.setTextFormat(Qt.TextFormat.RichText)
        about.setOpenExternalLinks(True)
        layout.addWidget(about)

        self.problem = _text("", 13, Colors.CORAL)
        self.problem.hide()
        layout.addWidget(self.problem)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setProperty("accent", True)
        save.setDefault(True)
        save.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

        self.ai_enabled.toggled.connect(self._update_visibility)
        self.use_anthropic.toggled.connect(self._update_visibility)
        self._update_visibility()

    def _key_field(self, provider: str, empty_hint: str) -> QLineEdit:
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        saved = secrets.get_api_key(provider)
        field.setPlaceholderText("A key is saved. Type a new one to replace it." if saved else empty_hint)
        return field

    def _update_visibility(self) -> None:
        enabled = self.ai_enabled.isChecked()
        self.ai_options.setVisible(enabled)
        self.anthropic_box.setVisible(enabled and self.use_anthropic.isChecked())
        self.openai_box.setVisible(enabled and not self.use_anthropic.isChecked())
        self._fit()

    def _say(self, label: QLabel, text: str, color: str) -> None:
        """Show a message under a section, or hide the label when there is none."""
        label.setText(text)
        label.setStyleSheet(f"color: {color};")
        label.setVisible(bool(text))
        self._fit()

    def _fit(self) -> None:
        """Make the window exactly as tall as what it shows.

        When Qt works out a window's smallest height it counts every wrapped paragraph
        as a single line, which squeezes the text fields. So the height is set here from
        the laid-out contents at the window's width, each time something appears or goes.
        """
        for box in (self.anthropic_box, self.openai_box, self.ai_options):
            box.layout().activate()
        self.layout().activate()
        width = self.width() if self.isVisible() else max(self.minimumWidth(), self.sizeHint().width())
        height = self.heightForWidth(width)
        if height > 0:
            self.setMinimumHeight(height)
            self.resize(width, height)

    def chosen_ai(self) -> AiSettings:
        return AiSettings(
            enabled=self.ai_enabled.isChecked(),
            provider=ANTHROPIC if self.use_anthropic.isChecked() else OPENAI_COMPATIBLE,
            anthropic_model=self.anthropic_model.text().strip() or AiSettings().anthropic_model,
            openai_url=self.openai_url.text().strip() or AiSettings().openai_url,
            openai_model=self.openai_model.text().strip() or AiSettings().openai_model,
        )

    def save(self) -> None:
        for provider, field in ((ANTHROPIC, self.anthropic_key), (OPENAI_COMPATIBLE, self.openai_key)):
            key = field.text().strip()
            if key:
                try:
                    secrets.set_api_key(provider, key)
                except secrets.SecretStoreError as error:
                    self._say(self.problem, str(error), Colors.CORAL)
                    return
                field.clear()
        self.settings.ai = self.chosen_ai()
        self.settings.sync()
        self.accept()

    # -- Updates ---------------------------------------------------------------------------

    def check_updates(self) -> None:
        self.check_button.setEnabled(False)
        self._say(self.update_result, "Checking\u2026", Colors.TEXT_MUTED)
        checker = self._check_for_updates or updates.check_for_updates
        self._task = BackgroundTask(checker, self)
        self._task.finished.connect(self._checked)
        self._task.start()

    def _checked(self, info: updates.UpdateInfo | None, error: Exception | None) -> None:
        self._task = None
        self.check_button.setEnabled(True)
        if error is not None or info is None:
            self._say(self.update_result, str(error) if error else "The check didn't work.", Colors.CORAL_SOFT)
        elif info.is_newer:
            self._say(
                self.update_result,
                f"Python Canvas {info.latest} is available. "
                f'<a style="color:{Colors.VIOLET_SOFT}" href="{info.page}">Download it from GitHub</a>',
                Colors.TEXT,
            )
        else:
            self._say(self.update_result, f"You have the latest version ({info.current}).", Colors.GREEN)
