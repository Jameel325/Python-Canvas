<p align="center">
  <img src="assets/python-canvas-icon-256.png" width="128" alt="Python Canvas logo">
</p>

<h1 align="center">Python Canvas</h1>

<p align="center">
  A simple, beautiful place to write and run Python.<br>
  Made for beginners. Free and open source.
</p>

<p align="center">
  <img src="docs/design/app-design.png" width="900" alt="Design concept for Python Canvas: a slim file list, a code editor and an output panel that explains a beginner's error in plain English">
</p>

<p align="center"><em>Design concept. The app is in early development.</em></p>

## What it is

Python Canvas is a desktop app for writing and running Python, made for people who are learning. It's simpler than an IDE: a slim file list, an editor and an output panel, with nothing else competing for your attention.

- **Ready the moment you install it.** Python comes built in, so there's nothing else to set up, and it never touches any other Python on your computer.
- **Errors explained in plain English.** When something goes wrong, Python Canvas tells you what happened and how to fix it, right next to Python's own message, so you learn to read those too. If a well-known package such as pygame is missing, one click installs it.
- **Works offline.** No accounts, no tracking. It only goes online to install packages, ask for an AI hint or check for updates, and only when you ask.
- **Real projects from day one.** Start from a blank script, a text game or a small package. Every project gets its own environment and a `requirements.txt`, the same habits professionals use, and the package installer shows exactly what it will add before it adds it.
- **A Terminal when you're ready for it.** The project's own Python is already switched on, so `pip` and `python` just work, and typing `python` opens the `>>>` prompt.
- **Optional AI hints with your own key.** Off by default. Works with Claude or with a model on your own computer through Ollama. You see exactly what will be sent before anything leaves your computer, and it gives hints first, with the full fix only if you ask.
- **Dark and calm.** Designed to look good and stay out of your way.

## Download and try it

Python 3.15 comes included, so there's nothing else to install.

- **Windows (64-bit):** [Download Python Canvas for Windows](https://github.com/Jameel325/Python-Canvas/releases/latest/download/PythonCanvas-Windows-Setup.exe)
- **Linux (64-bit):** [Download Python Canvas for Linux](https://github.com/Jameel325/Python-Canvas/releases/latest/download/PythonCanvas-Linux-x86_64.tar.gz)

These links always give you the newest version. Release notes and earlier versions are on the [Releases page](https://github.com/Jameel325/Python-Canvas/releases).

The Windows installer sets Python Canvas up for your account, without needing administrator rights. Because the app isn't signed yet, Windows SmartScreen may show "Windows protected your PC" the first time. Click **More info**, then **Run anyway**. Uninstalling (Settings > Apps) removes the app but keeps your projects.

On Linux, unpack the archive with `tar -xzf PythonCanvas-Linux-x86_64.tar.gz` and run `./python-canvas/python-canvas`. It's built on Ubuntu 22.04, so it should run on Ubuntu 22.04 or newer and similar distributions.

Want the very latest changes before they're released? Open the [Actions tab](https://github.com/Jameel325/Python-Canvas/actions/workflows/build.yml), click the newest successful "Build" run and download `windows-installer` or `linux-archive` from the Artifacts list at the bottom. You need to be signed in to GitHub, and each one arrives as a `.zip` with the download inside.

Python Canvas can tell you when a new version is out: open **Settings** and click **Check for updates**. It never checks by itself.

## Status

Python Canvas is in early development. Windows comes first, then Linux. "Built" means a step works and passes its automated tests; each step is then checked by hand on Windows.

| Step | What it adds | Status |
|---|---|---|
| 1. Skeleton | File list, editor, output panel, automatic saving | Built |
| 2. Run it | Built-in Python, Run button, `input()`, Stop | Built |
| 3. Friendly errors | Plain-English explanations for common beginner errors | Built |
| 4. Projects and packages | Starter templates, package installer, Terminal | Built |
| 5. AI hints | Optional, with your own API key or a local model | Built |
| 6. Ship it | Windows installer, Linux download, update check | Built |

Version 0.2.0 is the first release. Next: trying everything by hand on Windows and Linux.

The full plan, with every decision and how each step gets checked, is in [docs/PROJECT.md](docs/PROJECT.md).

## Development

Python Canvas is written in Python with Qt (PySide6). To run it from source you need Python 3.11 or newer.

```bash
git clone https://github.com/Jameel325/python-canvas.git
cd python-canvas
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m python_canvas
```

You can pass a folder to open it straight away: `python -m python_canvas path/to/project`.

The finished app ships with its own Python 3.15 for running learners' code. To use that same Python when running from source, download it once:

```bash
python tools/fetch_runtime.py
```

This puts a portable Python 3.15 from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) in a `runtime` folder, which Python Canvas finds by itself. Without it, Python Canvas uses the Python it is running on. To use a Python somewhere else, set the `PYTHON_CANVAS_RUNTIME` environment variable to its folder.

Run the tests with:

```bash
pytest
```

The tests open real windows without showing them on screen. On Linux servers without a display, set `QT_QPA_PLATFORM=offscreen` first. Every push runs them on Windows and Ubuntu with GitHub Actions, using the bundled Python 3.15 (see `.github/workflows/tests.yml`).

To make pictures of the app, run `python tools/render_screenshots.py --out build/screenshots`.

### Building the downloads

Every push to `main` builds the Windows installer and the Linux archive with GitHub Actions (see `.github/workflows/build.yml`), and publishing a release on GitHub (such as `v0.2.0`) attaches both to it automatically, under names that stay the same from version to version. To build the app yourself:

```bash
pip install -e ".[build]"
python -m PyInstaller packaging/python-canvas.spec --noconfirm
python tools/fetch_runtime.py --dest "dist/Python Canvas/runtime"    # on Linux: dist/python-canvas/runtime
```

The app ends up in `dist/Python Canvas` on Windows (`dist/python-canvas` on Linux). To check that a build works, start it with `--self-test report.txt`: it finds the bundled Python, makes a project environment with pip, runs a small program that uses `input()` and explains an error, then writes what it found to `report.txt`. On Windows, [Inno Setup 6](https://jrsoftware.org/isinfo.php) turns the folder into an installer: `iscc /DAppVersion=0.2.0 packaging\python-canvas.iss`.

The version number lives in one place, `src/python_canvas/__init__.py`.

The code lives in `src/python_canvas`:

- `core/`: everything that works without a window: file operations, finding the bundled Python, project environments, running programs and Terminal commands, packages and PyPI, project templates, AI hints, API keys and the update check
- `launcher/`: the small script that starts a learner's program inside the project's Python
- `errors/`: reading Python's errors and explaining them in plain English (one rule file per kind of error in `errors/rules`)
- `ui/`: the window, the file list, the editor, the output panel, the Terminal and the dialogs
- `resources/`: the bundled fonts (with their licences) and icons

`packaging/` holds the recipes for the Windows installer and the Linux archive, and `tools/` the helper scripts.

## Built with

- Python 3.15, bundled from [python-build-standalone](https://github.com/astral-sh/python-build-standalone)
- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/)
- [psutil](https://github.com/giampaolo/psutil), [Send2Trash](https://github.com/arsenetar/send2trash) and [keyring](https://github.com/jaraco/keyring)
- [PyInstaller](https://pyinstaller.org) and [Inno Setup](https://jrsoftware.org/isinfo.php) for the downloads

## License

Python Canvas is free software, released under the [GNU General Public License v3.0](LICENSE). Anyone can use, study, share and change it, and anyone who shares a changed version must share it under the same license.

Copyright © 2026 Jameel Al-Badrani

---

"Python" is a registered trademark of the Python Software Foundation. Python Canvas is an independent project and is not affiliated with or endorsed by the Python Software Foundation.
