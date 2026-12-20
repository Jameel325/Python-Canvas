"""Starting the Python Canvas app.

Run it with ``python -m python_canvas`` or the ``python-canvas`` command. An
optional folder path opens that folder, for example
``python -m python_canvas path/to/project``.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from python_canvas import APP_NAME, ORGANIZATION_NAME, __version__, platform_support, resources, theme
from python_canvas.settings import AppSettings


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create (or reuse) the ``QApplication`` with the Python Canvas look."""
    app = QApplication.instance()
    if app is None:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication(argv if argv is not None else sys.argv)
    assert isinstance(app, QApplication)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORGANIZATION_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):  # Qt 6.8 and later
        hints.setColorScheme(Qt.ColorScheme.Dark)
    resources.load_fonts()
    app.setFont(theme.ui_font(13))
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(resources.app_icon())
    return app


def main(argv: list[str] | None = None) -> int:
    """Start the app and return its exit code."""
    argv = list(sys.argv if argv is None else argv)
    if len(argv) > 1 and argv[1] == "--self-test":
        from python_canvas.self_test import run_self_test

        return run_self_test(Path(argv[2]) if len(argv) > 2 else None)
    platform_support.set_app_user_model_id()
    app = create_application(argv)

    # Imported here so the application object exists before any widget code runs.
    from python_canvas.ui.main_window import MainWindow

    window = MainWindow(AppSettings())
    window.show()
    platform_support.style_title_bar(int(window.winId()))
    folder = Path(argv[1]).expanduser() if len(argv) > 1 else None
    window.restore_session(folder)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
