"""Stopping a program together with everything it started.

A learner's program can start other programs (for example with
``subprocess``), and on Windows the ``python.exe`` in a virtual environment
is itself a small launcher that starts the real Python as a second process.
Stopping only the first process would leave the others running, so Stop
ends the whole family:

* On Linux the program runs in its own process group, which is ended in one
  go.
* On every system, the children are found with ``psutil`` and ended too,
  including any that were started at the very last moment.
"""

from __future__ import annotations

import os
import signal

import psutil


def kill_tree(pid: int, process_group: bool = False) -> None:
    """End process *pid* and all of its descendants.

    *process_group* says that *pid* leads its own process group (Linux), so
    the whole group can be ended at once. Errors for processes that already
    ended are ignored.
    """
    family = _family(pid)
    started = _create_time(family[0]) if family else None
    if process_group and hasattr(os, "killpg"):
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    _kill_all(family)
    if started is None:
        return
    # A child started while we were collecting the family would have been
    # missed. Look once more for processes whose parent was in the family.
    # Only processes created after the program started can be its children:
    # this matters on Windows, where process numbers are reused and an
    # unrelated older process may still name a reused number as its parent.
    ended = {process.pid for process in family}
    stragglers: list[psutil.Process] = []
    for process in psutil.process_iter(["ppid", "create_time"]):
        try:
            if (
                process.info["ppid"] in ended
                and process.pid not in ended
                and (process.info["create_time"] or 0) >= started - 0.5
            ):
                stragglers.append(process)
        except (psutil.Error, KeyError, TypeError):
            continue
    descendants: list[psutil.Process] = []
    for process in stragglers:
        descendants.extend(_family(process.pid))
    _kill_all(descendants)


def _family(pid: int) -> list[psutil.Process]:
    """The process and its descendants (the process first)."""
    try:
        parent = psutil.Process(pid)
    except psutil.Error:
        return []
    try:
        children = parent.children(recursive=True)
    except psutil.Error:
        children = []
    return [parent, *children]


def _create_time(process: psutil.Process) -> float | None:
    try:
        return process.create_time()
    except psutil.Error:
        return None


def _kill_all(processes: list[psutil.Process]) -> None:
    # Children first, so the parent can't start new ones in their place.
    for process in reversed(processes):
        try:
            process.kill()
        except psutil.Error:
            pass


def is_alive(pid: int) -> bool:
    """True if *pid* is still running (zombie processes count as ended)."""
    try:
        process = psutil.Process(pid)
        return process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False
