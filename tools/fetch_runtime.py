"""Download the Python that Python Canvas bundles, for development and tests.

Python Canvas runs learners' code with a portable Python from the
python-build-standalone project (the same builds that ``uv`` installs). This
script downloads the pinned version for the current system, checks it
against the published SHA-256 checksum and unpacks it.

Usage::

    python tools/fetch_runtime.py              # into runtime/ at the top of the repository
    python tools/fetch_runtime.py --dest DIR   # somewhere else

When running from source, Python Canvas finds ``runtime/`` automatically. For
another folder, set the ``PYTHON_CANVAS_RUNTIME`` environment variable to it.

Only the standard library is used, so this works before anything else is
installed.
"""

from __future__ import annotations

import argparse
import hashlib
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

#: The python-build-standalone release and Python version to use. Update both
#: (and the checksums) together, after checking the error explanations still
#: match the new version's messages.
RELEASE = "20261215"
PYTHON_VERSION = "3.15.3"

#: Target names and SHA-256 checksums of the "install_only" builds, from the
#: release's SHA256SUMS file.
BUILDS = {
    ("win32", "amd64"): (
        "x86_64-pc-windows-msvc",
        "99a8b2506ed3cf898e92b8eb1105dde2e86e22a22e107206c316edbe5082fa68",
    ),
    ("linux", "x86_64"): (
        "x86_64-unknown-linux-gnu",
        "77d546b24ce1aa47a12680ce41ed6daab65f55777fe56de6592a1bab71dbe49f",
    ),
}

DOWNLOAD_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    "{release}/cpython-{version}%2B{release}-{target}-install_only.tar.gz"
)

REPOSITORY = Path(__file__).resolve().parent.parent
MARKER = "PYTHON_CANVAS_RUNTIME.txt"


def build_for_this_system() -> tuple[str, str]:
    key = (sys.platform, platform.machine().lower())
    if key not in BUILDS:
        supported = ", ".join(f"{system} {machine}" for system, machine in BUILDS)
        raise SystemExit(f"No pinned Python build for {key[0]} {key[1]}. Supported: {supported}.")
    return BUILDS[key]


def download(url: str, target: Path) -> None:
    print(f"Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "python-canvas-fetch-runtime"})
    with urllib.request.urlopen(request, timeout=120) as response, open(target, "wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        received = 0
        shown = -1
        interactive = sys.stdout.isatty()
        while chunk := response.read(1024 * 1024):
            handle.write(chunk)
            received += len(chunk)
            if not total:
                continue
            percent = received * 100 // total
            if interactive:
                print(f"\r  {percent:3d}% of {total // (1024 * 1024)} MB", end="", flush=True)
            elif percent // 25 > shown:
                shown = percent // 25
                print(f"  {percent}% of {total // (1024 * 1024)} MB", flush=True)
    if interactive:
        print()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def safe_extract(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:gz") as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(destination, filter="data")
            return
        root = destination.resolve()
        for member in tar.getmembers():
            target = (destination / member.name).resolve()
            if root not in target.parents and target != root:
                raise SystemExit(f"Refusing to unpack {member.name}: it points outside the folder.")
        tar.extractall(destination)  # noqa: S202 (checked above)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dest", type=Path, default=REPOSITORY / "runtime", help="where to put the Python")
    parser.add_argument("--force", action="store_true", help="download again even if it is already there")
    options = parser.parse_args()

    target, checksum = build_for_this_system()
    destination = options.dest.resolve()
    expected_marker = f"{PYTHON_VERSION}+{RELEASE} {target}\n"
    marker = destination / MARKER
    if not options.force and marker.is_file() and marker.read_text(encoding="utf-8") == expected_marker:
        print(f"Python {PYTHON_VERSION} is already in {destination}")
        return 0

    url = DOWNLOAD_URL.format(release=RELEASE, version=PYTHON_VERSION, target=target)
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / "python.tar.gz"
        download(url, archive)
        actual = sha256_of(archive)
        if actual != checksum:
            raise SystemExit(f"Checksum mismatch for {url}\n  expected {checksum}\n  got      {actual}")
        unpacked = Path(temporary) / "unpacked"
        unpacked.mkdir()
        safe_extract(archive, unpacked)
        if destination.exists():
            if not marker.is_file() and any(destination.iterdir()):
                raise SystemExit(
                    f"{destination} already exists and wasn't made by this script, so it was left alone. "
                    "Choose another --dest."
                )
            shutil.rmtree(destination)
        shutil.move(str(unpacked / "python"), str(destination))
    marker.write_text(expected_marker, encoding="utf-8")
    executable = destination / ("python.exe" if sys.platform == "win32" else "bin/python3")
    print(f"Python {PYTHON_VERSION} is ready: {executable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
