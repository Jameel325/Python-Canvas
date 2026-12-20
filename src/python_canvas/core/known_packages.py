"""Well-known packages, by the name used to import them.

Some packages are imported under a different name than the one used to
install them (``import cv2`` comes from the ``opencv-python`` package). This
list maps import names to package names. It is deliberately short and
hand-checked: offering to install a misspelled name could pick up a harmful
look-alike package from the internet.
"""

from __future__ import annotations

#: Import name -> package name to install.
KNOWN_PACKAGES = {
    "requests": "requests",
    "numpy": "numpy",
    "pandas": "pandas",
    "matplotlib": "matplotlib",
    "scipy": "scipy",
    "seaborn": "seaborn",
    "sklearn": "scikit-learn",
    # The original pygame has no ready-made installs for recent Python
    # versions; pygame-ce is the maintained fork with the same import name.
    "pygame": "pygame-ce",
    "arcade": "arcade",
    "cv2": "opencv-python",
    "PIL": "pillow",
    "bs4": "beautifulsoup4",
    "yaml": "pyyaml",
    "flask": "flask",
    "django": "django",
    "openpyxl": "openpyxl",
    "docx": "python-docx",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "colorama": "colorama",
    "rich": "rich",
    "emoji": "emoji",
    "pyfiglet": "pyfiglet",
    "pyttsx3": "pyttsx3",
    "serial": "pyserial",
}


def package_for(import_name: str) -> str | None:
    """The package that provides *import_name*, if it is a well-known one."""
    return KNOWN_PACKAGES.get(import_name.split(".")[0])
