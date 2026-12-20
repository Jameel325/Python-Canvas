"""The output card on the right: the Output and Terminal tabs.

Every press of Run adds a run to the Output tab. The newest run is shown
open; earlier runs collapse into rows at the bottom and can be opened again
with a click.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from python_canvas.theme import Colors, ui_font
from python_canvas.ui.empty_state import EmptyState
from python_canvas.ui.output.run_view import RunSummaryRow, RunView
from python_canvas.ui.widgets import Card, SegmentedTabs

OUTPUT_TAB = 0
TERMINAL_TAB = 1

#: How many runs are kept. Older ones are removed.
MAX_RUNS = 12
#: How many earlier runs are listed under the open one.
MAX_HISTORY_ROWS = 4


class OutputCard(Card):
    """Shows what programs print, one run at a time, plus the Terminal tab."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.runs: list[RunView] = []
        self.current: RunView | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 16, 18, 6)
        self.tabs = SegmentedTabs(["Output", "Terminal"], header)
        header_layout.addWidget(self.tabs)
        header_layout.addStretch(1)
        self.version_label = QLabel("", header)
        self.version_label.setFont(ui_font(13))
        self.version_label.setStyleSheet(f"color: {Colors.TEXT_FAINT};")
        header_layout.addWidget(self.version_label)
        layout.addWidget(header)

        self.pages = QStackedWidget(self)
        layout.addWidget(self.pages, 1)

        # The output page scrolls when a run and its explanation are taller
        # than the window, instead of forcing the window to grow.
        self.output_scroll = QScrollArea(self.pages)
        self.output_scroll.setWidgetResizable(True)
        self.output_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.output_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.output_scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.output_scroll.viewport().setAutoFillBackground(False)
        self.output_page = QWidget()
        self.output_page.setAutoFillBackground(False)
        output_layout = QVBoxLayout(self.output_page)
        output_layout.setContentsMargins(18, 8, 18, 18)
        output_layout.setSpacing(0)
        self.output_empty = EmptyState(
            "Nothing has run yet",
            "Press Run (or F5) and whatever your program prints will appear here.",
            icon_name="play",
        )
        output_layout.addWidget(self.output_empty, 1)
        self.current_area = QVBoxLayout()
        self.current_area.setContentsMargins(0, 0, 0, 0)
        output_layout.addLayout(self.current_area)
        output_layout.addStretch(1)
        self.history_area = QVBoxLayout()
        self.history_area.setContentsMargins(0, 12, 0, 0)
        self.history_area.setSpacing(6)
        output_layout.addLayout(self.history_area)
        self.output_scroll.setWidget(self.output_page)
        self.pages.addWidget(self.output_scroll)

        self.terminal_page = EmptyState(
            "The Terminal is coming soon",
            "This is where you'll type commands such as python --version or pip install, "
            "always using this project's own Python.",
            icon_name="terminal",
        )
        self.pages.addWidget(self.terminal_page)

        self.tabs.current_changed.connect(self.pages.setCurrentIndex)

        self._clock = QTimer(self)
        self._clock.setInterval(30_000)
        self._clock.timeout.connect(self.refresh_times)
        self._clock.start()

    # -- Tabs and labels ---------------------------------------------------------------

    def set_terminal(self, terminal: QWidget) -> None:
        """Put the Terminal in its tab, in place of the placeholder."""
        self.pages.removeWidget(self.terminal_page)
        self.terminal_page.deleteLater()
        self.terminal_page = terminal
        self.pages.insertWidget(TERMINAL_TAB, terminal)
        self.pages.setCurrentIndex(self.tabs.current_index())

    def add_ai_panel(self, panel: QWidget) -> None:
        self.ai_panel = panel
        self.pages.addWidget(panel)

    def show_ai(self) -> None:
        """Show the AI hint panel in place of the tabs' pages."""
        self.pages.setCurrentWidget(self.ai_panel)

    def show_tab(self, index: int) -> None:
        self.tabs.set_current_index(index)
        self.pages.setCurrentIndex(index)

    def set_python_version(self, text: str, tooltip: str = "", problem: bool = False) -> None:
        self.version_label.setText(text)
        self.version_label.setToolTip(tooltip)
        color = Colors.CORAL if problem else Colors.TEXT_FAINT
        self.version_label.setStyleSheet(f"color: {color};")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    # -- Runs ----------------------------------------------------------------------------

    def new_run(self, script: Path) -> RunView:
        """Add a run for *script* and show it open."""
        number = self.runs[-1].number + 1 if self.runs else 1
        view = RunView(number, script, self.output_page)
        self.runs.append(view)
        while len(self.runs) > MAX_RUNS:
            oldest = self.runs.pop(0)
            oldest.deleteLater()
        self.show_tab(OUTPUT_TAB)
        self.show_run(view)
        return view

    def remove_run(self, view: RunView) -> None:
        """Remove a finished run from the list."""
        if view.is_active or view not in self.runs:
            return
        self.runs.remove(view)
        if self.current is view:
            self.current_area.removeWidget(view)
            self.current = None
            if self.runs:
                self.show_run(self.runs[-1])
            else:
                self.output_empty.show()
                self._rebuild_history()
        else:
            self._rebuild_history()
        view.deleteLater()

    def show_run(self, view: RunView) -> None:
        """Open *view* and collapse the others into rows."""
        if self.current is not None and self.current is not view:
            self.current_area.removeWidget(self.current)
            self.current.hide()
        self.current = view
        self.output_empty.hide()
        if self.current_area.indexOf(view) < 0:
            self.current_area.addWidget(view)
        view.show()
        self._rebuild_history()

    def _rebuild_history(self) -> None:
        while self.history_area.count():
            item = self.history_area.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        earlier = [view for view in reversed(self.runs) if view is not self.current]
        for view in earlier[:MAX_HISTORY_ROWS]:
            row = RunSummaryRow(view, self.output_page)
            row.clicked.connect(lambda _checked=False, v=view: self.show_run(v))
            self.history_area.addWidget(row)

    def history_rows(self) -> list[RunSummaryRow]:
        rows = []
        for index in range(self.history_area.count()):
            widget = self.history_area.itemAt(index).widget()
            if isinstance(widget, RunSummaryRow):
                rows.append(widget)
        return rows

    def refresh_times(self) -> None:
        for view in self.runs:
            view.refresh_status()
        for row in self.history_rows():
            row.update()
