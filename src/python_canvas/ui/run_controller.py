"""What happens when the learner presses Run or Stop.

The controller saves the open files, makes sure the project has its own
environment (creating it the first time), starts the program and connects
its output, input and ending to the output card and the editor.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from python_canvas.core import files
from python_canvas.core.environment import BROKEN, FOREIGN, READY, ProjectEnvironment
from python_canvas.core.preparation import EnvironmentBuilder, RuntimeProbe
from python_canvas.core.runner import ProgramRunner, RunResult
from python_canvas.core.runtime import Runtime, RuntimeInfo, RuntimeNotFoundError, clean_environment, find_runtime
from python_canvas.errors import analyze
from python_canvas.ui import dialogs
from python_canvas.ui.editor.editor_card import EditorCard
from python_canvas.ui.output import run_view
from python_canvas.ui.output.error_bubble import ErrorBubble
from python_canvas.ui.output.output_card import OutputCard
from python_canvas.ui.output.run_view import RunView

log = logging.getLogger(__name__)


class RunController(QObject):
    """Runs programs for the main window."""

    running_changed = Signal(bool)
    #: Emitted when a run ends, with its view and result.
    run_finished = Signal(object, object)
    #: The learner clicked "Show line" in an error explanation.
    show_location_requested = Signal(object)
    #: The learner clicked "Install" for a missing package in an explanation.
    install_requested = Signal(str)
    #: The learner clicked "Ask AI" for the error that stopped a run (its RunView).
    ask_ai_requested = Signal(object)

    def __init__(self, editor_card: EditorCard, output_card: OutputCard, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.editor_card = editor_card
        self.output_card = output_card
        self.runtime: Runtime | None = None
        self.info: RuntimeInfo | None = None
        self.runtime_problem = ""
        self._probe: RuntimeProbe | None = None
        self._waiting_for_probe: list[Callable[[], None]] = []
        #: Environments being created, by project: the builder and who is waiting.
        self._setups: dict[str, tuple[EnvironmentBuilder, list]] = {}
        self._runner: ProgramRunner | None = None
        self._view: RunView | None = None
        #: Replaceable so tests can answer the "replace the .venv?" question.
        self.confirm = dialogs.confirm
        self.find_runtime = find_runtime
        #: New environments get pip, so packages can be installed into them.
        #: Tests switch this off to create environments faster.
        self.environment_with_pip = True
        #: Whether "Ask AI" should be offered (set by the main window).
        self.ai_available: Callable[[], bool] = lambda: False

    # -- Runtime ----------------------------------------------------------------------

    def prepare(self) -> None:
        """Find the runtime and ask it for its version, in the background."""
        if self._probe is not None or self.info is not None:
            return
        try:
            self.runtime = self.find_runtime()
        except RuntimeNotFoundError as error:
            self._runtime_failed(str(error))
            return
        self._probe = RuntimeProbe(self.runtime, self)
        self._probe.finished.connect(self._on_probe_finished)
        self._probe.start()

    def _on_probe_finished(self, info: RuntimeInfo | None, problem: str) -> None:
        if info is None:
            self._runtime_failed(problem)
        else:
            self.info = info
            assert self.runtime is not None
            source = {
                "bundled": "built into Python Canvas",
                "override": "chosen with PYTHON_CANVAS_RUNTIME",
                "app": "the Python running Python Canvas (development mode)",
            }.get(self.runtime.source, "")
            self.output_card.set_python_version(
                f"Python {info.short_version}", f"Python {info.full_version}, {source}\n{self.runtime.executable}"
            )
        waiting, self._waiting_for_probe = self._waiting_for_probe, []
        for callback in waiting:
            callback()

    def _runtime_failed(self, problem: str) -> None:
        self.runtime_problem = problem
        self.output_card.set_python_version("Python missing", problem, problem=True)

    # -- Running -------------------------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self._view is not None and self._view.is_active

    @property
    def runner(self) -> ProgramRunner | None:
        return self._runner

    @property
    def current_view(self) -> RunView | None:
        return self._view

    def run(self, script: Path, project: Path) -> RunView | None:
        """Run *script*, stopping the program that is running first, if any."""
        if self.is_running:
            self.stop()
        if not self.editor_card.save_all():
            problem = self.editor_card.current_file.error if self.editor_card.current_file else ""
            view = self.output_card.new_run(script)
            view.add_note(f"Your code couldn't be saved, so it didn't run. {problem or ''}".strip())
            view.set_state(run_view.PROBLEM, "couldn't save")
            return view
        self.editor_card.clear_error_marks()
        view = self.output_card.new_run(script)
        view.project = project
        view.input_submitted.connect(self._on_input)
        self._view = view
        self._set_running(True)
        self.ensure_environment(
            project,
            lambda environment, problem: self._environment_ready(view, script, environment, problem),
            on_setup=lambda: self._show_setting_up(view),
        )
        return view

    def _show_setting_up(self, view: RunView) -> None:
        if view is self._view and view.is_active:
            view.set_state(run_view.SETTING_UP)
            view.add_note("Setting up this project's own Python. This only happens once and takes a few seconds.")
            view.setup_shown = True

    def _environment_ready(self, view: RunView, script: Path, environment, problem: str) -> None:
        if view is not self._view or not view.is_active:
            return  # a newer run has started, or this one was stopped
        if environment is None:
            if problem:
                self._end_with_problem(view, problem)
            else:
                view.add_note("Nothing ran. The project's .venv folder was left as it was.")
                view.set_state(run_view.CANCELLED)
                self._set_running(False)
            return
        if getattr(view, "setup_shown", False):
            view.add_note("All set.")
        self._start_program(view, environment, script)

    # -- Project environments -----------------------------------------------------------

    def ensure_environment(
        self,
        project: Path,
        on_ready: Callable[[ProjectEnvironment | None, str], None],
        on_setup: Callable[[], None] | None = None,
    ) -> None:
        """Make sure *project* has its own environment, creating it the first
        time, then call ``on_ready(environment, problem)``.

        ``environment`` is ``None`` when it couldn't be made; ``problem`` then
        explains why, or is empty if the learner chose not to replace a
        ``.venv`` made by another Python. *on_setup* is called if the
        environment has to be created, which takes a few seconds. Running
        code, installing packages and the Terminal all use this.
        """
        if self.info is None and not self.runtime_problem:
            self._waiting_for_probe.append(lambda: self.ensure_environment(project, on_ready, on_setup))
            self.prepare()
            return
        if self.info is None or self.runtime is None:
            on_ready(None, self.runtime_problem or "Python Canvas couldn't find its built-in Python.")
            return
        key = str(project)
        if key in self._setups:  # already being set up: wait for the same setup
            self._setups[key][1].append(on_ready)
            if on_setup is not None:
                on_setup()
            return
        environment = ProjectEnvironment(project, self.runtime, self.info)
        status = environment.status()
        if status.state == READY:
            on_ready(environment, "")
            return
        if status.state == FOREIGN and not self.confirm(
            self.editor_card.window(),
            "Replace this project's environment?",
            f"{status.detail} Python Canvas needs one made by its own Python. The old .venv folder "
            f"will move to the {files.trash_name()}, along with any packages installed in it.",
            "Replace it",
            False,
        ):
            on_ready(None, "")
            return
        if status.state in (FOREIGN, BROKEN):
            try:
                files.move_to_trash(environment.path)
            except files.FileOperationError as error:
                on_ready(None, str(error))
                return
        if on_setup is not None:
            on_setup()
        builder = EnvironmentBuilder(environment, with_pip=self.environment_with_pip, parent=self)
        self._setups[key] = (builder, [on_ready])

        def done(success: bool, problem: str) -> None:
            _builder, waiting = self._setups.pop(key, (builder, []))
            builder.deleteLater()
            for callback in waiting:
                callback(
                    environment if success else None, "" if success else f"Couldn't set up this project: {problem}"
                )

        builder.finished.connect(done)
        builder.start()

    def cancel_setup(self, project: Path) -> None:
        """Stop creating *project*'s environment."""
        entry = self._setups.pop(str(project), None)
        if entry is None:
            return
        builder, waiting = entry
        builder.blockSignals(True)
        builder.cancel()
        builder.deleteLater()
        for callback in waiting:
            callback(None, "Setting up was stopped. It will start again next time.")

    def _start_program(self, view: RunView, environment: ProjectEnvironment, script: Path) -> None:
        if not script.is_file():
            self._end_with_problem(view, f"{script.name} doesn't exist any more.")
            return
        runner = ProgramRunner(self)
        self._runner = runner
        runner.output.connect(view.append_output)
        runner.input_requested.connect(view.show_prompt)
        runner.finished.connect(lambda result: self._on_finished(runner, view, result))
        view.set_state(run_view.RUNNING)
        environment_variables = environment.activated_environment(clean_environment())
        runner.start(environment.python, script, environment.project, environment_variables)

    def _on_input(self, text: str) -> None:
        if self._runner is not None:
            self._runner.send_input(text)

    def stop(self) -> None:
        """Stop the running program (or the project setup) straight away."""
        view = self._view
        if view is None or not view.is_active:
            return
        if self._runner is None:
            view.add_note("Setup stopped. It will start again next time you press Run.")
            view.set_state(run_view.STOPPED)
            self._set_running(False)
            if view.project is not None:
                self.cancel_setup(view.project)
            return
        self._runner.stop()

    def _on_finished(self, runner: ProgramRunner, view: RunView, result: RunResult) -> None:
        view.transcript.flush()
        if result.failed_to_start:
            view.add_note(f"The program couldn't be started: {result.failed_to_start}")
            view.set_state(run_view.PROBLEM)
        elif result.stopped:
            view.add_note("Program stopped")
            view.set_state(run_view.STOPPED)
        elif result.exit_code == 0:
            view.set_state(run_view.FINISHED)
        else:
            view.set_state(run_view.FAILED, self._explain(view, result))
        if runner is self._runner:
            self._runner = None
        runner.deleteLater()
        if view is self._view:
            self._set_running(False)
        self.run_finished.emit(view, result)

    def _explain(self, view: RunView, result: RunResult) -> str:
        """Add the plain-English explanation of the error that stopped the run,
        mark the line in the editor, and return the run's status text."""
        try:
            analysis = analyze(result.stderr, result.report, view.project or view.script.parent, view.script)
        except Exception:  # explaining must never break running
            log.exception("Couldn't explain an error")
            analysis = None
        if analysis is None:
            return self._failure_text(result)
        _info, explanation = analysis
        view.explanation = explanation
        view.error_text = result.stderr
        bubble = ErrorBubble(explanation, view.script, show_ask_ai=self.ai_available())
        bubble.ask_ai_requested.connect(lambda _explanation, v=view: self.ask_ai_requested.emit(v))
        bubble.show_line_requested.connect(self.show_location_requested)
        bubble.install_requested.connect(self.install_requested)
        view.add_extra(bubble, space_above=12)
        if explanation.file is None or explanation.line is None:
            return "stopped with an error"
        if view is self._view:
            self.editor_card.mark_error(explanation.file, explanation.line, explanation.column, explanation.end_column)
        where = f"stopped at line {explanation.line}"
        if Path(explanation.file) != view.script:
            where += f" of {Path(explanation.file).name}"
        return where

    @staticmethod
    def _failure_text(result: RunResult) -> str:
        if result.report or "Traceback (most recent call last)" in result.stderr or "Error" in result.stderr:
            return "stopped with an error"
        return f"ended with exit code {result.exit_code}"

    def _end_with_problem(self, view: RunView, problem: str) -> None:
        view.add_note(problem)
        view.set_state(run_view.PROBLEM)
        if view is self._view:
            self._set_running(False)

    def _set_running(self, running: bool) -> None:
        self.editor_card.set_running(running)
        self.running_changed.emit(running)

    def shutdown(self) -> None:
        """End everything that is still running (the window is closing)."""
        for project in list(self._setups):
            self.cancel_setup(Path(project))
        if self._runner is not None:
            runner = self._runner
            runner.blockSignals(True)
            runner.stop()
            runner.wait(2000)
