"""A quick end-to-end check of an installed or packaged Python Canvas.

Run it with ``python-canvas --self-test`` (or the app's executable with
``--self-test``). It needs no screen. It checks that the bundled Python
starts, that a project environment with pip can be created, that a program
runs with output and ``input()``, and that an error gets explained. The
build workflow runs it on every packaged build before the installer is made.

The results go to the file given after ``--self-test``, or to the console.
"""

from __future__ import annotations

import subprocess
import tempfile
import traceback
from pathlib import Path


def _wait_for(signal, start, timeout_ms: int = 300_000):
    """Call *start*, then wait until *signal* fires; return its arguments."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    received: list = []

    def done(*args) -> None:
        received.extend(args)
        loop.quit()

    signal.connect(done)
    QTimer.singleShot(timeout_ms, loop.quit)
    start()
    if not received:
        loop.exec()
    return received


def run_self_test(report: Path | None = None) -> int:
    """Run the checks. Returns 0 when everything works, 1 otherwise."""
    from PySide6.QtCore import QCoreApplication

    from python_canvas import __version__
    from python_canvas.core.environment import READY, ProjectEnvironment
    from python_canvas.core.preparation import EnvironmentBuilder
    from python_canvas.core.runner import ProgramRunner
    from python_canvas.core.runtime import clean_environment, find_runtime, probe_runtime
    from python_canvas.errors import analyze

    QCoreApplication.instance() or QCoreApplication(["python-canvas-self-test"])
    lines = [f"Python Canvas {__version__} self-test"]
    failures = 0

    def check(passed: bool, text: str) -> bool:
        nonlocal failures
        lines.append(("ok    " if passed else "FAIL  ") + text)
        failures += 0 if passed else 1
        return passed

    try:
        runtime = find_runtime()
        info = probe_runtime(runtime)
        check(True, f"Python {info.full_version} found ({runtime.source}): {runtime.executable}")
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "self-test"
            project.mkdir()
            environment = ProjectEnvironment(project, runtime, info)
            builder = EnvironmentBuilder(environment, with_pip=True)
            success, problem = _wait_for(builder.finished, builder.start) or (False, "timed out")
            check(success and environment.status().state == READY, f"project environment created {problem}".strip())
            pip = subprocess.run(
                [str(environment.python), "-m", "pip", "--version"],
                capture_output=True,
                text=True,
                env=clean_environment(),
                timeout=120,
            )
            check(pip.returncode == 0, f"pip works in the environment: {pip.stdout.strip() or pip.stderr.strip()}")

            script = project / "main.py"
            script.write_text('name = input("Name? ")\nprint("Hello, " + name)\n', encoding="utf-8")
            runner = ProgramRunner()
            output: list[str] = []
            runner.output.connect(lambda text, _stream: output.append(text))
            runner.input_requested.connect(lambda _prompt: runner.send_input("Canvas"))
            environment_variables = environment.activated_environment(clean_environment())
            result = _wait_for(
                runner.finished, lambda: runner.start(environment.python, script, project, environment_variables)
            )
            check(
                bool(result) and result[0].exit_code == 0 and "Hello, Canvas" in "".join(output),
                "a program runs and input() works",
            )

            broken = project / "broken.py"
            broken.write_text('tries = 2\nprint("You have " + tries + " tries left")\n', encoding="utf-8")
            runner = ProgramRunner()
            result = _wait_for(
                runner.finished, lambda: runner.start(environment.python, broken, project, environment_variables)
            )
            analysis = analyze(result[0].stderr, result[0].report, project, broken) if result else None
            check(
                analysis is not None and analysis[1].title == "You can't join text and a number with +",
                "errors are explained",
            )
    except Exception:
        check(False, "unexpected problem:\n" + traceback.format_exc())

    try:
        import keyring

        backend = keyring.get_keyring()
        lines.append(f"info  password store for API keys: {type(backend).__module__}.{type(backend).__name__}")
    except Exception as error:  # only for information; AI hints are optional
        lines.append(f"info  no password store for API keys: {error}")
    lines.append("All checks passed." if failures == 0 else f"{failures} check(s) failed.")
    text = "\n".join(lines) + "\n"
    if report is not None:
        report.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if failures == 0 else 1
