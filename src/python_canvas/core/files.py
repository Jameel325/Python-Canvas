"""File and folder operations used by the file list and the editor.

All functions raise :class:`FileOperationError` with a message written for
the learner, so the user interface can show it as it is.

Deleting never removes anything for good: items go to the Recycle Bin (or the
Trash on Linux) through the ``send2trash`` package. If that is not possible,
nothing is deleted.
"""

from __future__ import annotations

import codecs
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

#: Housekeeping folders and files that the file list never shows.
HIDDEN_NAMES = frozenset(
    {
        ".venv",
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".ipynb_checkpoints",
        ".idea",
        ".vscode",
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
    }
)

#: File endings that are always hidden (compiled Python and our own temporary
#: files written while saving).
HIDDEN_SUFFIXES = (".pyc", ".pyo", ".pc-tmp")

#: Files larger than this are not opened in the editor.
MAX_EDITABLE_BYTES = 2 * 1024 * 1024

_WINDOWS_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
)
# These characters are not allowed in names on Windows. They are rejected on
# every system so that projects can be shared between computers.
_INVALID_CHARACTERS = frozenset('<>:"/\\|?*')


class FileOperationError(Exception):
    """A file operation failed. ``str(error)`` is a friendly explanation."""


class NotTextFileError(FileOperationError):
    """The file is not plain text, so it can't be opened in the editor."""


def is_hidden(name: str) -> bool:
    """Return True for housekeeping entries the file list should not show."""
    return name in HIDDEN_NAMES or name.endswith(HIDDEN_SUFFIXES)


def trash_name() -> str:
    """The name people know the trash by on this system."""
    return "Recycle Bin" if sys.platform == "win32" else "Trash"


def validate_name(name: str) -> str | None:
    """Check a new file or folder name.

    Returns a short explanation of the problem, or ``None`` when the name is
    fine. The rules follow Windows, which is the strictest common system.
    """
    if not name.strip():
        return "Please type a name."
    if name in {".", ".."}:
        return "That name is reserved. Please choose another one."
    bad = sorted({ch for ch in name if ch in _INVALID_CHARACTERS or ord(ch) < 32})
    if bad:
        shown = " ".join(ch if ord(ch) >= 32 else "control characters" for ch in bad)
        return f"Names can't contain these characters: {shown}"
    if name != name.lstrip(" "):
        return "Names can't start with a space."
    if name != name.rstrip(" ."):
        return "Names can't end with a space or a dot."
    if name.split(".")[0].upper() in _WINDOWS_RESERVED:
        return f'"{name}" is a name Windows keeps for itself. Please choose another one.'
    if len(name) > 200:
        return "That name is too long. Please choose a shorter one."
    return None


def with_default_extension(name: str, extension: str = ".py") -> str:
    """Add ``.py`` to a name typed without any extension.

    ``"game"`` becomes ``"game.py"``, while ``"notes.txt"`` and dot-files such
    as ``".gitignore"`` are left alone.
    """
    name = name.strip()
    if "." in name:
        return name
    return name + extension


def unique_name(folder: Path, stem: str = "untitled", extension: str = ".py") -> str:
    """Return a name like ``untitled.py`` that doesn't exist in *folder* yet."""
    candidate = f"{stem}{extension}"
    number = 2
    while (folder / candidate).exists():
        candidate = f"{stem} {number}{extension}"
        number += 1
    return candidate


def _check_new_name(folder: Path, name: str) -> Path:
    problem = validate_name(name)
    if problem:
        raise FileOperationError(problem)
    target = folder / name
    if target.exists():
        kind = "folder" if target.is_dir() else "file"
        raise FileOperationError(f'There is already a {kind} called "{name}" here.')
    return target


def create_file(folder: Path, name: str) -> Path:
    """Create an empty file called *name* inside *folder* and return its path."""
    target = _check_new_name(folder, name)
    try:
        with open(target, "x", encoding="utf-8"):
            pass
    except FileExistsError as error:
        raise FileOperationError(f'There is already a file called "{name}" here.') from error
    except OSError as error:
        raise FileOperationError(f'Couldn\'t create "{name}": {_reason(error)}') from error
    return target


def create_folder(folder: Path, name: str) -> Path:
    """Create a new folder called *name* inside *folder* and return its path."""
    target = _check_new_name(folder, name)
    try:
        target.mkdir()
    except FileExistsError as error:
        raise FileOperationError(f'There is already a folder called "{name}" here.') from error
    except OSError as error:
        raise FileOperationError(f'Couldn\'t create "{name}": {_reason(error)}') from error
    return target


def rename(path: Path, new_name: str) -> Path:
    """Rename the file or folder at *path* and return its new path.

    Changing only the capital letters of a name (``main.py`` to ``Main.py``)
    works too, even on Windows where names ignore case.
    """
    problem = validate_name(new_name)
    if problem:
        raise FileOperationError(problem)
    if new_name == path.name:
        return path
    target = path.with_name(new_name)
    if target.exists() and not _same_entry(path, target):
        kind = "folder" if target.is_dir() else "file"
        raise FileOperationError(f'There is already a {kind} called "{new_name}" here.')
    try:
        os.rename(path, target)
    except OSError as error:
        raise FileOperationError(f'Couldn\'t rename "{path.name}": {_reason(error)}') from error
    return target


def move_to_trash(path: Path, trash: Callable[[str], None] | None = None) -> None:
    """Move a file or folder to the Recycle Bin (Trash on Linux).

    *trash* can replace the real ``send2trash`` function, which tests use.
    If moving fails, the item is left exactly where it was.
    """
    if not path.exists():
        raise FileOperationError(f'"{path.name}" doesn\'t exist any more.')
    if trash is None:
        from send2trash import send2trash as trash
    try:
        trash(str(path))
    except Exception as error:  # send2trash raises different errors per system
        raise FileOperationError(
            f'Couldn\'t move "{path.name}" to the {trash_name()}, so nothing was deleted. {_reason(error)}'
        ) from error


def _same_entry(first: Path, second: Path) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _reason(error: BaseException) -> str:
    """Turn an operating system error into a short, friendly reason."""
    if isinstance(error, PermissionError):
        return "Another program may be using it, or you don't have permission to change it."
    if isinstance(error, FileNotFoundError):
        return "It doesn't exist any more."
    if isinstance(error, IsADirectoryError):
        return "It is a folder, not a file."
    message = getattr(error, "strerror", None) or str(error)
    message = message.strip()
    if message and not message.endswith("."):
        message += "."
    return message[:1].upper() + message[1:] if message else "Something went wrong."


# ---------------------------------------------------------------------------
# Reading and writing text files
# ---------------------------------------------------------------------------


@dataclass
class TextFile:
    """The text of a file, plus the details needed to save it back unchanged.

    ``text`` always uses ``"\\n"`` line endings. ``newline`` remembers what the
    file used on disk, and ``bom`` whether it started with a UTF-8 byte order
    mark, so saving keeps the file in the same format.
    """

    text: str
    newline: str = "\n"
    bom: bool = False


def read_text_file(path: Path) -> TextFile:
    """Read a UTF-8 text file for the editor.

    Raises :class:`NotTextFileError` for files that aren't plain text (such as
    pictures) or are too large to edit comfortably.
    """
    try:
        size = path.stat().st_size
        if size > MAX_EDITABLE_BYTES:
            raise NotTextFileError(f'"{path.name}" is too large to open here.')
        data = path.read_bytes()
    except NotTextFileError:
        raise
    except OSError as error:
        raise FileOperationError(f'Couldn\'t open "{path.name}": {_reason(error)}') from error
    if b"\x00" in data[:8192]:
        raise NotTextFileError(f"\"{path.name}\" isn't a text file, so it can't be shown here.")
    bom = data.startswith(codecs.BOM_UTF8)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise NotTextFileError(f"\"{path.name}\" isn't saved as UTF-8 text, so it can't be shown here.") from error
    newline = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return TextFile(text=text, newline=newline, bom=bom)


def write_text_file(path: Path, text: str, newline: str = "\n", bom: bool = False) -> None:
    """Save *text* to *path* as UTF-8.

    The text is first written to a temporary file next to the real one, which
    then replaces it in a single step. That way a crash or power cut while
    saving can never leave a half-written file behind. If another program
    holds the file open (common on Windows), the file is written directly.
    """
    if newline != "\n":
        text = text.replace("\n", newline)
    data = (codecs.BOM_UTF8 if bom else b"") + text.encode("utf-8")
    temporary = path.with_name(f".~{path.name}.{os.getpid()}.pc-tmp")
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
        return
    except OSError:
        _remove_quietly(temporary)
    # Fall back to writing the file in place.
    try:
        with open(path, "wb") as handle:
            handle.write(data)
    except OSError as error:
        raise FileOperationError(f'Couldn\'t save "{path.name}": {_reason(error)}') from error


def _remove_quietly(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def disk_stamp(path: Path) -> tuple[int, int] | None:
    """A cheap fingerprint (modification time and size) used to notice when
    another program changes a file. Returns ``None`` if the file is gone."""
    try:
        info = path.stat()
    except OSError:
        return None
    return (info.st_mtime_ns, info.st_size)
