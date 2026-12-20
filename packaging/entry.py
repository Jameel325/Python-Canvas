"""Starts Python Canvas in a packaged build (the PyInstaller entry point)."""

import sys

from python_canvas.app import main

if __name__ == "__main__":
    sys.exit(main())
