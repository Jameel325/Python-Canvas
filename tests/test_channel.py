"""Separating launcher messages from program output."""

from __future__ import annotations

import json

from python_canvas.core.channel import MARK, MESSAGE, TEXT, ChannelParser

TOKEN = "0123456789abcdef"


def frame(message: dict) -> str:
    return f"{MARK}{TOKEN}:{json.dumps(message)}{MARK}"


def collect(parser: ChannelParser, pieces: list[str]) -> list[tuple[str, object]]:
    items = []
    for piece in pieces:
        items.extend(parser.feed(piece))
    items.extend(parser.flush())
    # Join neighbouring text items, since splitting may cut text anywhere.
    merged: list[tuple[str, object]] = []
    for kind, item in items:
        if kind == TEXT and merged and merged[-1][0] == TEXT:
            merged[-1] = (TEXT, merged[-1][1] + item)
        else:
            merged.append((kind, item))
    return merged


def test_text_and_messages_are_separated():
    stream = "Guess a number\n" + frame({"type": "input", "prompt": "> "}) + "Too low!\n"
    assert collect(ChannelParser(TOKEN), [stream]) == [
        (TEXT, "Guess a number\n"),
        (MESSAGE, {"type": "input", "prompt": "> "}),
        (TEXT, "Too low!\n"),
    ]


def test_messages_split_across_pieces_at_every_position():
    stream = "before" + frame({"type": "error", "report": {"type": "ValueError"}}) + "after"
    expected = collect(ChannelParser(TOKEN), [stream])
    for cut in range(1, len(stream)):
        assert collect(ChannelParser(TOKEN), [stream[:cut], stream[cut:]]) == expected
    assert collect(ChannelParser(TOKEN), list(stream)) == expected


def test_markers_without_the_token_are_just_text():
    stream = f"{MARK}somebody-else:{{}}{MARK} hello"
    assert collect(ChannelParser(TOKEN), [stream]) == [(TEXT, stream)]


def test_unfinished_message_at_the_end_is_dropped():
    parser = ChannelParser(TOKEN)
    items = parser.feed("text" + f"{MARK}{TOKEN}:" + '{"type": "inp')
    assert items == [(TEXT, "text")]
    assert parser.flush() == []
