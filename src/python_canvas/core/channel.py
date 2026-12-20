"""Separating messages from the launcher out of a program's output.

While a learner's program runs, the launcher (see ``python_canvas/launcher``)
sends small messages to Python Canvas, for example "the program is waiting
for input" or "here are the details of the error that stopped it". They travel
inside the program's normal output, wrapped like this::

    \\x1e<secret token>:<JSON message>\\x1e

The token is random for every run, so text printed by the program can never
be mistaken for a message. :class:`ChannelParser` takes the raw output as it
arrives (in pieces of any size) and splits it into plain text and messages.
"""

from __future__ import annotations

import json
import secrets

MARK = "\x1e"

TEXT = "text"
MESSAGE = "message"


def new_token() -> str:
    """A fresh random token for one run."""
    return secrets.token_hex(16)


class ChannelParser:
    """Splits output into ``("text", str)`` and ``("message", dict)`` items."""

    def __init__(self, token: str) -> None:
        self._start = f"{MARK}{token}:"
        self._buffer = ""

    def feed(self, text: str) -> list[tuple[str, object]]:
        """Add newly arrived output and return everything that is complete."""
        self._buffer += text
        items: list[tuple[str, object]] = []
        while True:
            start = self._buffer.find(self._start)
            if start == -1:
                keep = self._possible_marker_start()
                ready = self._buffer[: len(self._buffer) - keep]
                self._buffer = self._buffer[len(ready) :]
                if ready:
                    items.append((TEXT, ready))
                return items
            if start > 0:
                items.append((TEXT, self._buffer[:start]))
            payload_start = start + len(self._start)
            end = self._buffer.find(MARK, payload_start)
            if end == -1:
                self._buffer = self._buffer[start:]  # wait for the rest
                return items
            payload = self._buffer[payload_start:end]
            self._buffer = self._buffer[end + 1 :]
            try:
                message = json.loads(payload)
            except ValueError:
                continue
            if isinstance(message, dict):
                items.append((MESSAGE, message))

    def flush(self) -> list[tuple[str, object]]:
        """Return whatever is left when the program has ended."""
        remaining, self._buffer = self._buffer, ""
        if not remaining or remaining.startswith(self._start):
            return []  # an unfinished message is dropped
        return [(TEXT, remaining)]

    def _possible_marker_start(self) -> int:
        """How many characters at the end of the buffer could be the start of
        a message, and must wait for more output before being shown."""
        if MARK not in self._buffer[-len(self._start) :]:
            return 0
        for length in range(min(len(self._start) - 1, len(self._buffer)), 0, -1):
            if self._start.startswith(self._buffer[-length:]):
                return length
        return 0
