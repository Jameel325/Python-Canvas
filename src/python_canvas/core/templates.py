"""Starter templates for new projects."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from python_canvas.core.files import FileOperationError, validate_name


@dataclass(frozen=True)
class Template:
    key: str
    title: str
    description: str
    #: Relative path -> file contents.
    files: dict[str, str]
    #: The file to open after creating the project.
    main: str = "main.py"


_REQUIREMENTS = (
    "# Packages this project needs, one per line.\n# Python Canvas adds packages here when you install them.\n"
)

BLANK = Template(
    "blank",
    "Blank script",
    "One empty Python file to start from.",
    {"main.py": '# Your program starts here.\n\nprint("Hello!")\n'},
)

TEXT_GAME = Template(
    "text-game",
    "Text game",
    "A number-guessing game that uses input(), loops and random numbers.",
    {
        "main.py": """# Guess the secret number
#
# Python picks a number between 1 and 20, and you have 5 tries to find it.
# Press Run (F5), then type your guesses in the box under the output.

import random

secret = random.randint(1, 20)
tries = 5

print("I'm thinking of a number between 1 and 20.")

while tries > 0:
    guess = int(input("Your guess: "))
    tries = tries - 1
    if guess == secret:
        print("You got it!")
        break
    elif guess < secret:
        print("Too low.")
    else:
        print("Too high.")
    print(f"Tries left: {tries}")
else:
    print(f"Out of tries! The number was {secret}.")
""",
    },
)

SMALL_PACKAGE = Template(
    "package",
    "Small package",
    "A program split into a package of modules, with a requirements.txt.",
    {
        "main.py": """# This program uses the "greetings" package in the folder next to it.

from greetings import greet, shout

print(greet("World"))
print(shout("Python is fun"))
""",
        "greetings/__init__.py": '''"""A small package of friendly messages."""

from greetings.messages import greet, shout

__all__ = ["greet", "shout"]
''',
        "greetings/messages.py": '''"""Functions that build messages."""


def greet(name):
    """Return a friendly greeting for name."""
    return f"Hello, {name}!"


def shout(text):
    """Return text in capital letters with an exclamation mark."""
    return text.upper() + "!"
''',
        "requirements.txt": _REQUIREMENTS,
    },
)

TEMPLATES = (BLANK, TEXT_GAME, SMALL_PACKAGE)


def create_project(parent: Path, name: str, template: Template) -> Path:
    """Make a new project folder called *name* inside *parent* from *template*."""
    problem = validate_name(name)
    if problem:
        raise FileOperationError(problem)
    folder = parent / name
    if folder.exists() and any(folder.iterdir()):
        raise FileOperationError(f"There is already a folder called \u201c{name}\u201d with files in it.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for relative, text in template.files.items():
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise FileOperationError(f"Couldn't create the project: {error.strerror or error}") from error
    return folder
