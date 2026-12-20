# Python Canvas — Project Description

> The single source of truth for Python Canvas: what it is, the decisions behind it and the build plan. Update it whenever a decision changes.

## What it is
**Python Canvas** is a free, open-source desktop app for writing and running **Python only**, made for learning. Think of the interactive coding canvas on boot.dev, but as a standalone app you can use for any subject or project.

It's deliberately **simpler than an IDE**: a slim file list, an editor and an output panel, and nothing else competing for attention. A clean, modern look is the main thing that sets it apart from existing beginner tools.

**v1 is a success when** a beginner can install it, start a project, write and run code, understand their errors and install a package, all without leaving the app.

## Who it's for
- Me (Jameel), to learn Python with
- Beginners in general, including people who have never installed Python

## Core principles
- **Simple first.** Simpler than an IDE. Only the features a learner needs; when in doubt, it goes in "Not in v1".
- **Looks great.** Clean and modern, so learning feels inviting rather than technical.
- **Offline by default.** Everything works with no internet connection, except installing packages, cloud AI feedback and checking for updates (only when the user clicks). No accounts, no tracking.
- **Zero setup.** Ships with its own bundled Python, so there's nothing else to install, and it never touches any other Python on the computer.
- **Teaches through errors.** When something goes wrong, it explains it in plain English, shown next to Python's real error so learners also get used to reading those.
- **Safe to experiment.** Mistakes are easy to recover from: work saves automatically, deleted files go to the Recycle Bin, and a stuck program can always be stopped.
- **No built-in lessons or exercises.** It's a friendly editor, not a course.
- **Free for everyone.** Open source under GPL-3.0, built to help people learn.

## Main features
1. **Layout: slim file list, editor, output**
   - File list: one project folder; create, rename and delete files and folders. Deleted items go to the Recycle Bin. Housekeeping folders such as `.venv` and `__pycache__` are hidden.
   - Editor: one file at a time, picked from the file list (no tabs). Python syntax highlighting, line numbers, automatic indentation, and the Tab key inserting 4 spaces. Work saves automatically.
   - Output panel with two tabs: **Output** (where Run shows results) and **Terminal**.
   - Look: the dark "Canvas" design: floating cards on a dotted dark background with violet-to-coral accents. Each Run gets its own card in the output, and error explanations appear as speech bubbles. Reference: [the app design](design/app-design.png).
2. **Run button (and F5)**
   - Runs the current file with the project's Python, from the file's own folder (so `open("data.txt")` finds a file sitting next to the script).
   - Output appears as the program prints it, and `input()` works.
   - A Stop button ends stuck programs straight away, with a calm "Program stopped" message rather than an error.
   - Code always runs in a separate process, so a crash or an endless loop can never freeze the editor.
3. **Friendly error explanations (offline)**
   - Covers the most common beginner errors at launch (starter list in the appendix).
   - Each explanation says what went wrong, the likely cause and how to fix it, in two or three short sentences, and can show the values involved (e.g. "`tries` is the number 2").
   - Points at the last line of *your* code in the traceback, not at lines inside Python's own files. Clicking it jumps there.
   - Errors outside the list still get a general explanation of that error type.
   - A `ModuleNotFoundError` for a well-known package offers to install it (see feature 4).
4. **Projects, packages and the Terminal**
   - "New project" templates: blank script, text game, small package.
   - Each project gets its own virtual environment, created automatically the first time it's needed and kept in a hidden `.venv` folder inside the project (the same convention VS Code and uv use).
   - A simple "Install package" button. Each install is also added to the project's `requirements.txt`, so the environment can be rebuilt on another computer.
   - One-click install offers only appear for a built-in list of well-known packages, which also maps import names to package names (`cv2` → `opencv-python`, `PIL` → `pillow`, `pygame` → `pygame-ce`, since the original pygame has no ready-made installs for recent Python versions). This matters because a typo can match a malicious look-alike package on PyPI.
   - The Terminal tab opens with the project's environment active, so `python` and `pip` always mean the project's own. It's built in two stages: commands first, then the live `>>>` prompt.
5. **Optional AI feedback (bring your own AI)**
   - Off and hidden by default.
   - In Settings, the user can paste their own API key (e.g. Claude) or point it at a local model (e.g. Ollama).
   - The key is stored in the system's secure credential store (Windows Credential Manager), never in a plain settings file.
   - When set up, an "Ask AI" button sends the current file and the error, and shows feedback in a side panel. Nothing is sent without a click.
   - Feedback gives hints first: what's wrong and where to look. The full corrected code appears only if the user asks, so the learner still does the fixing.
6. **Check for updates**
   - A button in Settings that checks GitHub for a newer version of Python Canvas, only when clicked.
   - New Python versions arrive inside Python Canvas updates, tested together with the error explanations. There's no separate Python updater.

## Platforms
- **Windows first** (Windows 10 and 11, 64-bit).
- **Linux later**, from the same codebase.
- **English only.** No translations planned.

## Tech choices
- Written in **Python with Qt (PySide6)**, so Windows and Linux share one codebase.
- Bundles **Python 3.15** from **python-build-standalone** on both Windows and Linux: portable, self-contained builds maintained by Astral (the same ones `uv` installs), which include pip, `venv` and tkinter.
  - *Why not the official Windows embeddable package?* Python's docs say it leaves out pip and Tcl/Tk (so `tkinter` and `turtle` don't work) and is meant to sit inside another app rather than be used directly, and users report that creating virtual environments with it fails. This app needs all three.
  - *Why 3.15?* It's the newest version, it reads and writes text files as UTF-8 by default (avoiding a classic Windows error with non-English text), and the packages beginners use most already support it.
- One pinned Python version for everyone, so error messages and explanations always match.
- Per-project virtual environments, so `pip install` never touches the rest of the computer.
- The Terminal is the trickiest part, because Qt has no ready-made terminal widget. It runs each command through the system's own shell and shows the live `>>>` prompt by running the project's Python in interactive mode with Python's basic prompt, so it doesn't need Windows' pseudo console (see "Decisions made while building").
- **How it's built:** every change goes through GitHub Actions, which runs the checks on Windows and builds the installer (free for public repos).

## Build plan (in order)
Each step ends with checks you can do yourself without reading any code.

1. **Skeleton:** window with the file list, editor and output panel; open a folder; create, rename and delete files; automatic saving.
   - **Check:** open a folder, create `hello.py`, type in it, close and reopen the app: your text is still there without pressing Save. Delete a file: it's in the Recycle Bin.
2. **Run it:** bundled Python and the project's environment; Run button and F5; Output tab; `input()` support; Stop button.
   - **Check:** `print("hi")` shows instantly; `input("Name? ")` shows its question and accepts typing; `while True: pass` stops within a second of pressing Stop.
   - **Check:** all of the above works on a clean Windows PC with no Python installed, on one that has another Python installed, and on Windows 10. Doing this now proves the bundled Python works before anything else is built on top of it.
3. **Friendly errors:** offline explanations for the starter list; click-to-jump to the line.
   - **Check:** trigger each error in the starter list on purpose: each one shows its explanation, and clicking it jumps to the right line.
4. **Projects, packages and the Terminal:** templates, "Install package" button, `requirements.txt`, Terminal tab (commands first, then the live `>>>` prompt).
   - **Check:** each template runs straight away; installing `requests` works and adds it to `requirements.txt`; `import pygame` offers to install pygame-ce; `python --version` in the Terminal shows the bundled version, even on a PC with another Python installed; typing `python` gives a working `>>>` prompt.
5. **Optional AI feedback:** settings for an API key or local model; "Ask AI" panel.
   - **Check:** with AI off, nothing AI-related is visible; with it on, asking about a broken script gives a hint without rewriting the file; the key isn't in any plain-text file.
6. **Ship it:** Windows installer with Python bundled, the "Check for updates" button, then a Linux build.
   - **Check:** the installer works on a clean Windows PC; uninstalling removes the app but keeps the user's projects; Check for updates finds a newer test release.
   - Windows SmartScreen warns about new installers, especially unsigned ones, which can scare beginners. Plan for code signing before sharing it widely.

## Not in v1
A debugger, autocomplete, linting or auto-formatting, Git integration, tabs or more than one project open at once, a light theme (dark only for now), other themes or plugins, Jupyter notebooks, other programming languages, translations, built-in lessons, a separate Python updater.

**Ideas for later:** underlining syntax errors while typing; a variables view.

## Similar tools, and how this one differs
- **Thonny** is the closest match: free and open source (MIT), made for beginners, bundles Python, explains errors in an Assistant panel, and has a package manager and a step-by-step debugger. Actively maintained.
- **Mu** was a beginner editor built with Python and Qt. It stopped being developed in 2025.
- **IDLE** comes with Python and is very basic.

What Python Canvas does differently:
- A clean, modern look that's simpler than an IDE.
- Treats every project as a folder with its own environment and `requirements.txt`, building real-world habits from day one.
- Starter templates.
- Optional AI that gives hints rather than answers.

Worth studying before building: Thonny's Assistant and package manager, and **friendly-traceback**, an open-source library of beginner-friendly error explanations (check it supports Python 3.15 before reusing any of it).

## Decisions (20 December 2026)
- **Layout:** slim file list, editor and output. Simpler than an IDE, not a mini VS Code.
- **Terminal:** included in v1.
- **License:** free and open source under GPL-3.0: anyone can use, change and share it, nobody can turn it into a closed product, and the author's name stays on it. Can still switch (for example to MIT) before the repo goes public.
- **Name:** Python Canvas. Fine for a free project under the Python Software Foundation's trademark policy.
- **Look:** the "Canvas" design, dark only.
- **Logo:** "Bloom", a violet-to-coral paint blob holding a `>_` code prompt. The app icon puts it on its own dark tile so it stays dark on any taskbar; inside the app the blob appears on its own. Files are in the repo's `assets/` folder (SVG, PNG sizes, Windows `.ico`); see [the logo sheet](design/logo.png). It doesn't use or imitate Python's two-snake logo.
- **Repo:** public GitHub repository at `github.com/Jameel325/python-canvas`. It uses Git's standard SHA-1 format, because GitHub's SHA-256 option only entered public preview in December 2026 and not every Git tool supports it yet.
- **Language:** English only.
- **Python:** 3.15, updated through app updates rather than a separate updater.

## Decisions made while building (December 2026)
- **Packaging:** PyInstaller makes the app folder (one folder rather than one file, so it starts quickly and antivirus tools are less likely to flag it), the bundled Python goes in a `runtime` folder next to it, and Inno Setup turns that into the Windows installer. The installer is per-user, so no administrator rights are needed, and uninstalling removes the app and its bundled Python but never the learner's projects or settings. Linux gets a `.tar.gz` of the same folder.
- **Checking builds:** the app has a `--self-test` mode that finds the bundled Python, makes a project environment with pip, runs a program that uses `input()` and explains an error, all without a window. Every build runs it before the download is published.
- **Version number:** kept in one place, `src/python_canvas/__init__.py`. The installer's name and the update check read it from there.
- **Terminal:** commands run through the system's shell (Command Prompt on Windows, `sh` on Linux) with the project's environment switched on. Typing `python` on its own opens the project's Python in interactive mode with Python's basic `>>>` prompt (`PYTHON_BASIC_REPL`), because the newer coloured prompt needs a real console window. `cd` and `clear` are handled by the Terminal itself, and Stop ends a command and anything it started. Programs that draw full-screen in a console won't look right there; they can still be run with Run.
- **Installing packages:** the installer looks up the exact name on PyPI (no guessing at similar names, so a typo can't quietly install a different package), shows what pip will install before installing anything, installs into the project's `.venv` with the bundled Python, and records the exact version in `requirements.txt`. The one-click offer after a `ModuleNotFoundError` only appears for packages on the built-in list (`src/python_canvas/core/known_packages.py`).
- **AI hints:** two kinds of provider. Claude goes through Anthropic's Messages API (default model `claude-haiku-5-5`, changeable in Settings). Any OpenAI-compatible server also works, such as Ollama on the same computer (default `http://localhost:11434/v1` with `llama3.2`). API keys live in the system's password store through the `keyring` library (Windows Credential Manager on Windows). On a computer with no password store, a key can't be saved, but a local server that needs no key still works. Very long files and errors are shortened before sending.
- **Update check:** asks GitHub for the latest release, only when "Check for updates" is clicked, and links to its page. It never downloads or installs anything by itself.

## Still to decide
- **Code signing:** cost and provider, before a public release.
- **Linux format:** whether to add an AppImage or Flatpak next to the `.tar.gz`.

## Status
Step 1 (skeleton) is built: the window with the file list, editor and output panel; opening a folder; creating, renaming and deleting files and folders (deleted items go to the Recycle Bin); automatic saving; and the dark Canvas look. It passes its automated tests.

Step 2 (run it) is built: Run and F5 run the open file in a separate process with the project's own Python, from the file's folder; output appears as it is printed; `input()` works through an input box that lights up when the program is waiting; Stop (or Shift+F5) ends the program and anything it started within a second, with a calm "Program stopped". Each project gets its own `.venv` the first time code runs, and a `.venv` made by a different Python is only replaced after asking. The app looks for its Python in a `runtime` folder next to it; `tools/fetch_runtime.py` downloads the pinned Python 3.15.3 build for development and CI. The hands-on checks on Windows (a clean PC, one with another Python, and Windows 10) are still to do.

Step 3 (friendly errors) is built: when an error stops a program, a card under its output explains in plain English what went wrong, the likely cause and how to fix it, with the values involved (such as "`tries` is the number 2") and, where there's a clear one, a corrected line that is checked to be valid Python. Python's own message stays visible next to it. The card points at the last line of the learner's own code (never at Python's or a package's files), the editor marks that line and underlines the failing part, and "Show line 19" jumps there, opening the right file. Every error on the starter list below has its own explanation, written for Python 3.15's exact messages; other errors get a general explanation of their type. The launcher reports the exact failing expression and the values involved; if that report is ever missing, the explanation is built from the printed traceback instead.

Step 4 (projects, packages and the Terminal) is built. **New project** (in the folder menu at the top, or Ctrl+Shift+N) offers three starters: a blank script, a text game and a small package, and each one runs straight away. **Packages** in the file list opens the package installer: type a name, see the package's description and exactly what will be installed, then install it into the project's `.venv`. It's recorded in `requirements.txt`, and one button installs everything already listed there. When a program stops because a well-known package is missing, the error card offers to install it in one click (`import pygame` installs pygame-ce). The **Terminal** tab runs commands with the project's environment switched on, so `python --version` shows the bundled Python 3.15 and `pip` installs into the project; `python` on its own gives a live `>>>` prompt. `cd`, `clear`, Up and Down for earlier commands, and Stop work too.

Step 5 (AI hints) is built, and it stays off and hidden until it's turned on in **Settings**, where the learner picks Claude (with their own API key) or another AI server such as a local Ollama. With it on, the error card gets an **Ask AI** button. It first shows exactly what will be sent (the open file and the error, nothing else) and sends only when **Send** is clicked. The answer is a hint; **Show me the fix** asks for the full fix. Keys go in the system's password store, never in a file. The tests use fake servers, never real keys or the network.

Step 6 (ship it) is built. Every push to `main` builds a Windows installer and a Linux `.tar.gz`, each with Python 3.15.3 bundled, and checks each build with `--self-test` before uploading it. Publishing a release on GitHub attaches both to it under names that never change, so the README's download links always give the newest version. If a release ever ends up without them, starting the Build workflow by hand with the release's tag attaches them. **Check for updates** in Settings asks GitHub for the latest release, only when clicked.

Automated tests (about 220, covering the editor, files, running, stopping, environments, every starter-list error, templates, packages, the Terminal, AI hints and the update check) run on Windows and Ubuntu with GitHub Actions on every push, using the bundled Python 3.15. Next: the hands-on checks on Windows for steps 2 to 6 (a clean PC, one with another Python installed, and Windows 10, plus installing, the SmartScreen prompt and uninstalling), then the first release.

## Appendix: starter error list
- `SyntaxError`: missing colon, unclosed bracket or quote
- `IndentationError`
- `NameError`: a typo, or a variable used before it's created
- `TypeError`: mixing text and numbers, wrong number of arguments, calling something that isn't a function
- `ValueError`: e.g. `int("abc")`
- `IndexError`, `KeyError`, `AttributeError`
- `ZeroDivisionError`
- `FileNotFoundError`: often the wrong folder or a typo in the name
- `ModuleNotFoundError`: package not installed, or a typo
- A file named like a module it imports (e.g. `random.py`), which breaks `import random`
- `UnboundLocalError`, `RecursionError`
