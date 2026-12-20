"""Running programs in a separate process (build step 2)."""

from __future__ import annotations

import re
import sys
import textwrap
import time
from pathlib import Path

import psutil
import pytest
from PySide6.QtCore import QTimer

from python_canvas.core.process_tree import is_alive
from python_canvas.core.runner import STDERR, STDOUT, ProgramRunner
from python_canvas.core.runtime import clean_environment


class Recording:
    """Everything a runner reported during one run."""

    def __init__(self) -> None:
        self.output: list[tuple[str, str]] = []
        self.prompts: list[str] = []
        self.result = None

    def text(self, stream: str = STDOUT) -> str:
        return "".join(text for text, kind in self.output if kind == stream)


def write(folder: Path, code: str, name: str = "main.py") -> Path:
    script = folder / name
    script.write_text(textwrap.dedent(code), encoding="utf-8")
    return script


def run(qtbot, runtime, script: Path, answers=(), stop_after_ms=None, timeout=20_000) -> Recording:
    recording = Recording()
    runner = ProgramRunner()
    answers = list(answers)

    def on_prompt(prompt: str) -> None:
        recording.prompts.append(prompt)
        if answers:
            runner.send_input(answers.pop(0))

    runner.output.connect(lambda text, stream: recording.output.append((text, stream)))
    runner.input_requested.connect(on_prompt)
    with qtbot.waitSignal(runner.finished, timeout=timeout) as blocker:
        runner.start(runtime.executable, script, script.parent, clean_environment())
        if stop_after_ms is not None:
            QTimer.singleShot(stop_after_ms, runner.stop)
    recording.result = blocker.args[0]
    return recording


def test_print_shows_up(qtbot, tmp_path, runtime):
    recording = run(qtbot, runtime, write(tmp_path, 'print("hi")\n'))
    assert recording.text() == "hi\n"
    assert recording.result.succeeded
    assert recording.result.exit_code == 0


def test_output_arrives_while_the_program_is_still_running(qtbot, tmp_path, runtime):
    script = write(
        tmp_path,
        """
        import time
        print("first", flush=False)
        time.sleep(30)
        """,
    )
    runner = ProgramRunner()
    received = []
    runner.output.connect(lambda text, stream: received.append(text))
    with qtbot.waitSignal(runner.finished, timeout=20_000):
        runner.start(runtime.executable, script, tmp_path, clean_environment())
        # "first" must appear long before the program ends.
        qtbot.waitUntil(lambda: "first\n" in "".join(received), timeout=10_000)
        runner.stop()


def test_input_shows_its_question_and_accepts_typing(qtbot, tmp_path, runtime):
    script = write(
        tmp_path,
        """
        name = input("Name? ")
        print("Hello,", name)
        """,
    )
    recording = run(qtbot, runtime, script, answers=["Jameel"])
    assert recording.prompts == ["Name? "]
    assert recording.text() == "Hello, Jameel\n"
    # The prompt travels as a message, so it never leaks into the plain output.
    assert "Name?" not in recording.text()


def test_endless_loop_stops_within_a_second(qtbot, tmp_path, runtime):
    script = write(tmp_path, "while True:\n    pass\n")
    runner = ProgramRunner()
    with qtbot.waitSignal(runner.started, timeout=20_000):
        runner.start(runtime.executable, script, tmp_path, clean_environment())
    pid = runner.pid()
    qtbot.wait(300)
    with qtbot.waitSignal(runner.finished, timeout=5_000) as blocker:
        began = time.monotonic()
        runner.stop()
    assert time.monotonic() - began < 1.0
    assert blocker.args[0].stopped
    qtbot.waitUntil(lambda: not is_alive(pid), timeout=2_000)


def test_stop_also_ends_programs_the_program_started(qtbot, tmp_path, runtime):
    script = write(
        tmp_path,
        """
        import subprocess, sys
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        print("child", child.pid, flush=True)
        while True:
            pass
        """,
    )
    runner = ProgramRunner()
    received = []
    runner.output.connect(lambda text, stream: received.append(text))
    with qtbot.waitSignal(runner.finished, timeout=30_000) as blocker:
        runner.start(runtime.executable, script, tmp_path, clean_environment())
        qtbot.waitUntil(lambda: "child" in "".join(received), timeout=20_000)
        runner.stop()
    assert blocker.args[0].stopped
    child_pid = int(re.search(r"child (\d+)", "".join(received)).group(1))
    qtbot.waitUntil(lambda: not is_alive(child_pid), timeout=3_000)


def test_program_runs_in_its_own_folder(qtbot, tmp_path, runtime):
    (tmp_path / "games").mkdir()
    (tmp_path / "games" / "data.txt").write_text("found me", encoding="utf-8")
    script = write(tmp_path / "games", 'print(open("data.txt").read())\n')
    recording = run(qtbot, runtime, script)
    assert recording.text() == "found me\n"


def test_imports_find_modules_next_to_the_program(qtbot, tmp_path, runtime):
    write(tmp_path, "def greet(name):\n    return 'Hello ' + name\n", "helpers.py")
    script = write(tmp_path, "import helpers\nprint(helpers.greet('Sam'))\n")
    assert run(qtbot, runtime, script).text() == "Hello Sam\n"


def test_program_sees_normal_python_details(qtbot, tmp_path, runtime):
    script = write(
        tmp_path,
        """
        import os, sys
        print(__name__)
        print(os.path.basename(sys.argv[0]))
        print(os.path.basename(__file__))
        print("PYTHON_CANVAS" in "".join(os.environ))
        """,
    )
    assert run(qtbot, runtime, script).text().split() == ["__main__", "main.py", "main.py", "False"]


def test_any_language_prints_correctly(qtbot, tmp_path, runtime):
    script = write(tmp_path, 'print("مرحبا", "héllo", "👋")\nprint(input())\n')
    recording = run(qtbot, runtime, script, answers=["سلام"])
    assert recording.text() == "مرحبا héllo 👋\nسلام\n"


def test_errors_are_reported_with_a_normal_traceback(qtbot, tmp_path, runtime):
    script = write(tmp_path, 'tries = 2\nprint("You have " + tries + " tries left")\n')
    recording = run(qtbot, runtime, script)
    result = recording.result
    assert result.exit_code == 1 and not result.succeeded
    stderr = recording.text(STDERR)
    assert stderr.startswith("Traceback (most recent call last):")
    assert "launcher" not in stderr and "runpy" not in stderr
    assert 'File "' in stderr and "main.py" in stderr and "line 2" in stderr
    assert stderr.rstrip().endswith('TypeError: can only concatenate str (not "int") to str')
    report = result.report
    assert report["type"] == "TypeError"
    assert report["values"]["tries"] == {"type": "int", "repr": "2"}
    frame = report["frames"][-1]
    assert frame["user"] and frame["line"] == 2
    assert frame["col"] == 6 and frame["end_col"] == 25


def test_exit_codes_are_passed_on(qtbot, tmp_path, runtime):
    recording = run(qtbot, runtime, write(tmp_path, "import sys\nsys.exit(3)\n"))
    assert recording.result.exit_code == 3
    assert recording.result.report is None


def test_missing_interpreter_is_reported(qtbot, tmp_path):
    script = write(tmp_path, 'print("hi")\n')
    runner = ProgramRunner()
    with qtbot.waitSignal(runner.finished, timeout=10_000) as blocker:
        runner.start(tmp_path / "no-python-here", script, tmp_path, clean_environment())
    assert blocker.args[0].failed_to_start


@pytest.mark.skipif(sys.platform == "win32", reason="process groups are a Linux feature")
def test_program_leads_its_own_process_group(qtbot, tmp_path, runtime):
    import os

    script = write(tmp_path, "import time\ntime.sleep(30)\n")
    runner = ProgramRunner()
    with qtbot.waitSignal(runner.started, timeout=20_000):
        runner.start(runtime.executable, script, tmp_path, clean_environment())
    try:
        assert os.getpgid(runner.pid()) == runner.pid()
    finally:
        with qtbot.waitSignal(runner.finished, timeout=5_000):
            runner.stop()


def test_no_leftover_processes_after_many_short_runs(qtbot, tmp_path, runtime):
    script = write(tmp_path, 'print("quick")\n')
    before = {p.pid for p in psutil.Process().children(recursive=True)}
    for _ in range(3):
        assert run(qtbot, runtime, script).text() == "quick\n"
    qtbot.wait(200)
    after = {p.pid for p in psutil.Process().children(recursive=True) if p.status() != psutil.STATUS_ZOMBIE}
    assert after <= before
