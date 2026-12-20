"""Optional AI hints, keys in the password store and the update check (steps 5 and 6).

Every web request here goes to a fake, so the tests never use the network
or real API keys.
"""

from __future__ import annotations

import io
import json
import urllib.error

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from python_canvas.core import ai, secrets, updates
from python_canvas.ui.output.error_bubble import ErrorBubble
from python_canvas.ui.settings_dialog import SettingsDialog


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class Recorder:
    """A fake ``urlopen`` that records requests and returns a fixed answer."""

    def __init__(self, answer: dict | None = None, error: Exception | None = None) -> None:
        self.answer, self.error, self.requests = answer, error, []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return FakeResponse(json.dumps(self.answer).encode())

    def body(self, index: int = -1) -> dict:
        return json.loads(self.requests[index].data.decode())

    def headers(self, index: int = -1) -> dict:
        return {name.lower(): value for name, value in self.requests[index].header_items()}


class FakeKeyring:
    """Stands in for the system's password store."""

    def __init__(self, works: bool = True) -> None:
        self.saved: dict[tuple[str, str], str] = {}
        self.works = works

    def get_keyring(self):
        return self if self.works else type("FailKeyring", (), {"priority": 0})()

    priority = 1

    def get_password(self, service, name):
        return self.saved.get((service, name))

    def set_password(self, service, name, value):
        self.saved[(service, name)] = value

    def delete_password(self, service, name):
        self.saved.pop((service, name), None)


@pytest.fixture
def keyring(monkeypatch):
    fake = FakeKeyring()
    monkeypatch.setattr(secrets, "_keyring", lambda: fake)
    return fake


# -- The AI client -----------------------------------------------------------------------


def test_anthropic_request_contains_only_the_question():
    recorder = Recorder({"content": [{"type": "text", "text": "Look at line 19."}]})
    settings = ai.AiSettings(enabled=True)
    question = ai.first_question("main.py", "print('a' + 1)\n", "TypeError: can only concatenate str")
    reply = ai.ask(settings, "test-key", [{"role": "user", "content": question}], opener=recorder)
    assert reply == "Look at line 19."
    request = recorder.requests[0]
    assert request.full_url == "https://api.anthropic.com/v1/messages"
    headers = recorder.headers()
    assert headers["x-api-key"] == "test-key" and headers["anthropic-version"] == "2023-06-01"
    body = recorder.body()
    assert body["model"] == "claude-haiku-5-5"
    assert body["system"] == ai.SYSTEM_PROMPT and "hints, not answers" in body["system"]
    assert body["messages"] == [{"role": "user", "content": question}]
    assert "print('a' + 1)" in question and "TypeError" in question and "main.py" in question


def test_openai_compatible_servers_such_as_ollama():
    recorder = Recorder({"choices": [{"message": {"content": "Check the types on that line."}}]})
    settings = ai.AiSettings(enabled=True, provider=ai.OPENAI_COMPATIBLE, openai_model="llama3.2")
    reply = ai.ask(settings, None, [{"role": "user", "content": "hi"}], opener=recorder)
    assert reply == "Check the types on that line."
    assert recorder.requests[0].full_url == "http://localhost:11434/v1/chat/completions"
    assert "authorization" not in recorder.headers()
    body = recorder.body()
    assert body["model"] == "llama3.2"
    assert body["messages"][0] == {"role": "system", "content": ai.SYSTEM_PROMPT}


def test_ai_problems_are_explained():
    settings = ai.AiSettings(enabled=True)
    refused = Recorder(error=urllib.error.HTTPError("u", 401, "Unauthorized", {}, None))
    with pytest.raises(ai.AiError, match="key was refused"):
        ai.ask(settings, "bad", [], opener=refused)
    offline = Recorder(error=urllib.error.URLError("down"))
    with pytest.raises(ai.AiError, match="Couldn't reach Anthropic"):
        ai.ask(settings, "key", [], opener=offline)
    with pytest.raises(ai.AiError, match="API key"):
        ai.ask(settings, None, [], opener=Recorder({}))


def test_long_files_and_errors_are_shortened():
    question = ai.first_question("big.py", "x = 1\n" * 10_000, "E\n" * 10_000)
    assert len(question) < 30_000 and "left out" in question


# -- Keys --------------------------------------------------------------------------------------


def test_keys_go_to_the_password_store(keyring):
    secrets.set_api_key("anthropic", "secret-123")
    assert keyring.saved == {("Python Canvas", "anthropic-api-key"): "secret-123"}
    assert secrets.get_api_key("anthropic") == "secret-123"
    secrets.delete_api_key("anthropic")
    assert secrets.get_api_key("anthropic") is None


def test_no_password_store_means_no_saved_key(monkeypatch):
    monkeypatch.setattr(secrets, "_keyring", lambda: FakeKeyring(works=False))
    assert not secrets.store_available()
    with pytest.raises(secrets.SecretStoreError, match="no secure password store"):
        secrets.set_api_key("anthropic", "secret-123")


def test_settings_keep_the_key_out_of_the_settings_file(qtbot, keyring, settings, tmp_path):
    dialog = SettingsDialog(None, settings)
    qtbot.addWidget(dialog)
    assert not dialog.ai_options.isVisible()  # off by default
    dialog.ai_enabled.setChecked(True)
    dialog.anthropic_key.setText("secret-xyz")
    dialog.save()
    assert settings.ai.enabled and settings.ai.provider == ai.ANTHROPIC
    assert settings.ai.anthropic_model == "claude-haiku-5-5"
    assert keyring.saved[("Python Canvas", "anthropic-api-key")] == "secret-xyz"
    ini = (tmp_path / "settings" / "settings.ini").read_text()
    assert "secret-xyz" not in ini and "enabled=true" in ini


def test_settings_fields_always_have_room(qtbot, keyring, settings):
    settings.ai = ai.AiSettings(enabled=True)
    newer = updates.UpdateInfo("0.2.0", "0.3.0", "https://example.test/release")
    dialog = SettingsDialog(None, settings, check_for_updates=lambda: newer)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)

    def fields_have_room() -> bool:
        fields = [field for field in dialog.findChildren(QLineEdit) if field.isVisible()]
        return bool(fields) and all(field.height() >= field.sizeHint().height() for field in fields)

    qtbot.waitUntil(fields_have_room, timeout=2_000)
    dialog.use_openai.setChecked(True)
    qtbot.waitUntil(fields_have_room, timeout=2_000)
    qtbot.mouseClick(dialog.check_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: "0.3.0 is available" in dialog.update_result.text(), timeout=5_000)
    qtbot.waitUntil(fields_have_room, timeout=2_000)
    tall = dialog.height()
    dialog.ai_enabled.setChecked(False)
    assert not dialog.ai_options.isVisible() and dialog.height() < tall


# -- Ask AI in the window ------------------------------------------------------------------


@pytest.fixture
def broken_run(qtbot, window, tmp_path):
    project = tmp_path / "game"
    project.mkdir()
    (project / "main.py").write_text('tries = 2\nprint("You have " + tries + " tries left")\n')
    window.runs.environment_with_pip = False
    window.open_folder(project)
    window.open_file(project / "main.py")

    def run():
        window.run_current_file()
        qtbot.waitUntil(lambda: not window.runs.is_running, timeout=60_000)
        return window.runs.current_view.findChild(ErrorBubble)

    return run


def test_nothing_ai_related_shows_when_ai_is_off(window, broken_run):
    bubble = broken_run()
    assert bubble.ask_ai_button is None
    assert not window.ai_available()


def test_ask_ai_shows_what_is_sent_and_sends_only_on_click(qtbot, window, broken_run, keyring):
    settings = window.settings.ai
    settings.enabled = True
    window.settings.ai = settings
    keyring.saved[("Python Canvas", "anthropic-api-key")] = "test-key"
    calls = []

    def fake_ask(ai_settings, key, messages):
        calls.append((key, [dict(message) for message in messages]))
        return "Hint: look at the types on line 2." if len(calls) == 1 else 'Use an f-string: `f"{tries}"`.'

    window.ai_panel._ask = fake_ask
    bubble = broken_run()
    assert bubble.ask_ai_button is not None
    qtbot.mouseClick(bubble.ask_ai_button, Qt.MouseButton.LeftButton)
    panel = window.ai_panel
    assert window.output_card.pages.currentWidget() is panel
    assert 'print("You have " + tries' in panel.question and "TypeError" in panel.question
    assert panel.preview.toPlainText() == panel.question
    assert calls == []  # nothing is sent until Send is pressed

    qtbot.mouseClick(panel.send_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: panel.answer.isVisible(), timeout=5_000)
    assert calls[0] == ("test-key", [{"role": "user", "content": panel.question}])
    assert "Hint" in panel.answer.toPlainText()
    assert panel.fix_button.isVisible()  # the fix only comes when asked for

    qtbot.mouseClick(panel.fix_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not panel.fix_button.isVisible(), timeout=5_000)
    sent = calls[1][1]
    assert sent[-1] == {"role": "user", "content": ai.FIX_REQUEST}
    assert sent[-2]["role"] == "assistant"
    assert "f-string" in panel.answer.toPlainText()


# -- Updates -------------------------------------------------------------------------------------


def test_versions_compare_as_numbers():
    assert updates.version_key("v0.10.0") > updates.version_key("0.9.3")
    assert updates.UpdateInfo("0.2.0", "0.3.0", "page").is_newer
    assert not updates.UpdateInfo("0.2.0", "0.2.0", "page").is_newer


def test_update_check_asks_github():
    recorder = Recorder({"tag_name": "v0.3.0", "html_url": "https://github.com/x/y/releases/tag/v0.3.0"})
    info = updates.check_for_updates("0.2.0", opener=recorder)
    assert recorder.requests[0].full_url == "https://api.github.com/repos/Jameel325/python-canvas/releases/latest"
    assert info.latest == "0.3.0" and info.is_newer


def test_update_check_problems():
    none_yet = Recorder(error=urllib.error.HTTPError("u", 404, "Not Found", {}, None))
    with pytest.raises(updates.UpdateCheckError, match="No versions"):
        updates.check_for_updates("0.2.0", opener=none_yet)
    with pytest.raises(updates.UpdateCheckError, match="Couldn't reach GitHub"):
        updates.check_for_updates("0.2.0", opener=Recorder(error=urllib.error.URLError("down")))


def test_check_for_updates_button(qtbot, settings):
    newer = updates.UpdateInfo("0.2.0", "0.3.0", "https://example.test/release")
    dialog = SettingsDialog(None, settings, check_for_updates=lambda: newer)
    qtbot.addWidget(dialog)
    qtbot.mouseClick(dialog.check_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: "0.3.0 is available" in dialog.update_result.text(), timeout=5_000)
    latest = updates.UpdateInfo("0.2.0", "0.2.0", "page")
    dialog._check_for_updates = lambda: latest
    qtbot.mouseClick(dialog.check_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: "latest version" in dialog.update_result.text(), timeout=5_000)
