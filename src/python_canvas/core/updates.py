"""Checking GitHub for a newer version of Python Canvas.

This only happens when the learner presses "Check for updates" in Settings.
New versions of Python come inside Python Canvas updates, so there is no
separate Python updater.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from python_canvas import REPOSITORY, __version__

LATEST_RELEASE_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"


class UpdateCheckError(Exception):
    """The check didn't work. ``str(error)`` explains why."""


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: str
    page: str

    @property
    def is_newer(self) -> bool:
        return version_key(self.latest) > version_key(self.current)


def version_key(text: str) -> tuple[int, ...]:
    """``"v0.10.2"`` -> ``(0, 10, 2)``, so versions compare correctly."""
    return tuple(int(part) for part in re.findall(r"\d+", text.lstrip("vV").split("-")[0])) or (0,)


def check_for_updates(
    current: str = __version__, opener: Callable = urllib.request.urlopen, timeout: float = 20
) -> UpdateInfo:
    request = urllib.request.Request(
        LATEST_RELEASE_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"python-canvas/{current}"},
    )
    try:
        with opener(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise UpdateCheckError("No versions have been published on GitHub yet.") from error
        raise UpdateCheckError(f"GitHub answered with an error ({error.code}). Try again later.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise UpdateCheckError("Couldn't reach GitHub. Check your internet connection and try again.") from error
    except ValueError as error:
        raise UpdateCheckError("GitHub sent an answer Python Canvas couldn't read.") from error
    tag = str(data.get("tag_name") or "")
    if not tag:
        raise UpdateCheckError("GitHub sent an answer Python Canvas couldn't read.")
    return UpdateInfo(current=current, latest=tag.lstrip("vV"), page=str(data.get("html_url") or RELEASES_PAGE))
