# PyInstaller build description for Python Canvas.
#
# Build with:  python -m PyInstaller packaging/python-canvas.spec --noconfirm
# The app ends up in dist/Python Canvas (Windows) or dist/python-canvas (Linux).
# The bundled Python for learners' code is added afterwards as a "runtime"
# folder next to the executable (see .github/workflows/build.yml).

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
SOURCE = ROOT / "src"
NAME = "Python Canvas" if sys.platform == "win32" else "python-canvas"

# Files the app opens by path at run time: fonts, icons and the launcher
# script that the bundled Python runs.
datas = [
    (str(SOURCE / "python_canvas" / "resources"), "python_canvas/resources"),
    (str(SOURCE / "python_canvas" / "launcher" / "launcher.py"), "python_canvas/launcher"),
]

# Modules that are only imported indirectly.
hiddenimports = collect_submodules("send2trash") + collect_submodules("keyring.backends")

analysis = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SOURCE)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "test", "unittest", "pydoc_data"],
    noarchive=False,
)
python_code = PYZ(analysis.pure)
executable = EXE(
    python_code,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    icon=str(ROOT / "assets" / "python-canvas.ico"),
    console=False,
    upx=False,
)
COLLECT(executable, analysis.binaries, analysis.datas, name=NAME, upx=False)
