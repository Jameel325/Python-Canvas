"""Looking up a package on PyPI, the Python Package Index.

PyPI has no search service, so packages are looked up by their exact name.
This only happens when the learner asks for it.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from python_canvas import __version__
from python_canvas.core.packages import normalize

PYPI_URL = "https://pypi.org/pypi/{name}/json"


class PackageLookupError(Exception):
    """The package couldn't be looked up. ``str(error)`` explains why."""


class PackageNotFound(PackageLookupError):
    """There is no package with that name."""


@dataclass(frozen=True)
class PackageInfo:
    name: str
    version: str
    summary: str
    page: str


def lookup(name: str, opener: Callable = urllib.request.urlopen, timeout: float = 20) -> PackageInfo:
    """Details of the newest version of package *name*."""
    url = PYPI_URL.format(name=urllib.parse.quote(normalize(name)))
    request = urllib.request.Request(url, headers={"User-Agent": f"python-canvas/{__version__}"})
    try:
        with opener(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise PackageNotFound(
                f"There's no package called \u201c{name}\u201d on PyPI. Check the spelling."
            ) from error
        raise PackageLookupError(f"PyPI answered with an error ({error.code}). Try again in a moment.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise PackageLookupError("Couldn't reach PyPI. Check your internet connection and try again.") from error
    except ValueError as error:
        raise PackageLookupError("PyPI sent an answer Python Canvas couldn't read.") from error
    info = data.get("info", {})
    package = info.get("name") or name
    return PackageInfo(
        name=package,
        version=str(info.get("version", "")),
        summary=str(info.get("summary") or "").strip(),
        page=str(info.get("package_url") or f"https://pypi.org/project/{package}/"),
    )
