"""Optional AI hints, using the learner's own AI provider.

Nothing here runs unless the learner has turned AI hints on in Settings and
then presses "Ask AI". Only the open file and its error are sent, and the
learner sees exactly that text before sending it.

Two kinds of provider are supported:

* Claude, through Anthropic's Messages API (needs an API key), and
* any server that speaks the OpenAI chat completions API, such as a local
  Ollama (``http://localhost:11434/v1``), which usually needs no key.

The AI is asked to give hints first. The corrected code only comes when
the learner asks for it, so they still do the fixing.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from python_canvas import __version__

ANTHROPIC = "anthropic"
OPENAI_COMPATIBLE = "openai"

DEFAULT_ANTHROPIC_MODEL = "claude-haiku-5-5"
DEFAULT_OPENAI_URL = "http://localhost:11434/v1"
DEFAULT_OPENAI_MODEL = "llama3.2"

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"

#: How much of a file or an error is sent at most.
_MAX_CODE = 20_000
_MAX_ERROR = 6_000

SYSTEM_PROMPT = (
    "You are a patient, encouraging Python tutor for a beginner. They show you their program and the error "
    "Python gave them. Give hints, not answers: explain in plain, friendly English what the error means, point "
    "to the line and the idea worth looking at, and ask a guiding question if it helps. Do not write the "
    "corrected code unless they ask for it. Keep it short, about 120 words at most."
)
FIX_REQUEST = (
    "I'd like to see the fix now, please. Show the corrected lines of code and explain in one or two sentences "
    "what changed."
)


@dataclass
class AiSettings:
    enabled: bool = False
    provider: str = ANTHROPIC
    anthropic_model: str = DEFAULT_ANTHROPIC_MODEL
    openai_url: str = DEFAULT_OPENAI_URL
    openai_model: str = DEFAULT_OPENAI_MODEL

    @property
    def model(self) -> str:
        return self.anthropic_model if self.provider == ANTHROPIC else self.openai_model

    @property
    def provider_name(self) -> str:
        if self.provider == ANTHROPIC:
            return "Claude (Anthropic)"
        return f"the AI server at {self.openai_url}"

    def needs_key(self) -> bool:
        return self.provider == ANTHROPIC


class AiError(Exception):
    """Asking the AI didn't work. ``str(error)`` explains why."""


def first_question(file_name: str, code: str, error: str) -> str:
    """The message sent when the learner presses Send: the file and the error."""
    if len(code) > _MAX_CODE:
        code = code[:_MAX_CODE] + "\n# (the rest of the file was left out)"
    error = error.strip()
    if len(error) > _MAX_ERROR:
        error = "(earlier lines left out)\n" + error[-_MAX_ERROR:]
    return (
        f"Here is my Python program, {file_name}:\n\n```python\n{code}\n```\n\n"
        f"When I ran it, Python said:\n\n```\n{error}\n```\n\nCan you give me a hint?"
    )


def ask(
    settings: AiSettings,
    api_key: str | None,
    messages: list[dict[str, str]],
    opener: Callable = urllib.request.urlopen,
    timeout: float = 90,
) -> str:
    """Send the conversation *messages* and return the AI's reply."""
    if settings.provider == ANTHROPIC:
        if not api_key:
            raise AiError("Add your Anthropic API key in Settings first.")
        url = ANTHROPIC_URL
        headers = {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}
        body = {"model": settings.model, "max_tokens": 800, "system": SYSTEM_PROMPT, "messages": messages}
    else:
        url = settings.openai_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        body = {
            "model": settings.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
            "temperature": 0.3,
        }
    headers.update({"content-type": "application/json", "User-Agent": f"python-canvas/{__version__}"})
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with opener(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise AiError(_http_problem(error.code, settings)) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        where = "Anthropic" if settings.provider == ANTHROPIC else settings.openai_url
        raise AiError(
            f"Couldn't reach {where}. Check your internet connection (or that the server is running)."
        ) from error
    except ValueError as error:
        raise AiError("The AI sent an answer Python Canvas couldn't read.") from error
    try:
        if settings.provider == ANTHROPIC:
            text = "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")
        else:
            text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise AiError("The AI sent an answer Python Canvas couldn't read.") from error
    if not text.strip():
        raise AiError("The AI sent an empty answer. Try again.")
    return text.strip()


def _http_problem(code: int, settings: AiSettings) -> str:
    if code in (401, 403):
        return "The API key was refused. Check it in Settings."
    if code == 404:
        return f"The model \u201c{settings.model}\u201d or the address wasn't found. Check them in Settings."
    if code == 429:
        return "Too many requests right now, or your account's limit was reached. Wait a moment and try again."
    if code >= 500:
        return "The AI service had a problem. Try again in a moment."
    return f"The AI service answered with an error ({code})."
