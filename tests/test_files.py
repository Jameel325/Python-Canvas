"""File and folder operations (no windows involved)."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest

from python_canvas.core import files


class TestNames:
    @pytest.mark.parametrize("name", ["main.py", "my game.py", "data_2.txt", ".gitignore", "Notes"])
    def test_good_names_pass(self, name):
        assert files.validate_name(name) is None

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("", "type a name"),
            ("   ", "type a name"),
            ("a/b.py", "can't contain"),
            ("what?.py", "can't contain"),
            (" main.py", "start with a space"),
            ("main.py.", "end with a space or a dot"),
            ("CON", "Windows keeps"),
            ("nul.txt", "Windows keeps"),
            ("..", "reserved"),
        ],
    )
    def test_bad_names_explain_the_problem(self, name, expected):
        problem = files.validate_name(name)
        assert problem is not None
        assert expected in problem

    def test_default_extension_is_added_only_when_missing(self):
        assert files.with_default_extension("game") == "game.py"
        assert files.with_default_extension("notes.txt") == "notes.txt"
        assert files.with_default_extension(".gitignore") == ".gitignore"

    def test_unique_name_counts_up(self, tmp_path):
        assert files.unique_name(tmp_path) == "untitled.py"
        (tmp_path / "untitled.py").touch()
        (tmp_path / "untitled 2.py").touch()
        assert files.unique_name(tmp_path) == "untitled 3.py"

    @pytest.mark.parametrize("name", [".venv", "__pycache__", ".git", "module.pyc", ".~main.py.12.pc-tmp"])
    def test_housekeeping_entries_are_hidden(self, name):
        assert files.is_hidden(name)

    def test_normal_entries_are_not_hidden(self):
        assert not files.is_hidden("main.py")
        assert not files.is_hidden(".env")


class TestCreateRename:
    def test_create_file_and_folder(self, tmp_path):
        created = files.create_file(tmp_path, "hello.py")
        assert created.is_file() and created.read_text() == ""
        folder = files.create_folder(tmp_path, "data")
        assert folder.is_dir()

    def test_create_refuses_existing_names(self, tmp_path):
        files.create_file(tmp_path, "hello.py")
        with pytest.raises(files.FileOperationError, match="already a file"):
            files.create_file(tmp_path, "hello.py")
        with pytest.raises(files.FileOperationError, match="already a file"):
            files.create_folder(tmp_path, "hello.py")

    def test_rename(self, tmp_path):
        original = files.create_file(tmp_path, "old.py")
        renamed = files.rename(original, "new.py")
        assert renamed == tmp_path / "new.py"
        assert renamed.exists() and not original.exists()

    def test_rename_refuses_to_overwrite(self, tmp_path):
        first = files.create_file(tmp_path, "a.py")
        files.create_file(tmp_path, "b.py")
        with pytest.raises(files.FileOperationError, match="already a file"):
            files.rename(first, "b.py")
        assert first.exists()

    def test_rename_can_change_only_capital_letters(self, tmp_path):
        original = files.create_file(tmp_path, "main.py")
        renamed = files.rename(original, "Main.py")
        assert renamed.name == "Main.py"
        assert [p.name for p in tmp_path.iterdir()] == ["Main.py"]


class TestTrash:
    def test_move_to_trash_uses_the_trash_function(self, tmp_path):
        target = files.create_file(tmp_path, "old.py")
        received = []
        files.move_to_trash(target, trash=received.append)
        assert received == [str(target)]

    def test_failed_trash_keeps_the_file(self, tmp_path):
        target = files.create_file(tmp_path, "keep.py")

        def broken(_path):
            raise OSError("no trash here")

        with pytest.raises(files.FileOperationError, match="nothing was deleted"):
            files.move_to_trash(target, trash=broken)
        assert target.exists()

    @pytest.mark.skipif(sys.platform == "win32", reason="uses a private Linux trash folder")
    def test_real_trash_on_linux(self, tmp_path):
        # Run send2trash in a separate process with a private trash folder,
        # so the test never touches the real Trash.
        target = tmp_path / "project" / "gone.py"
        target.parent.mkdir()
        target.write_text("print('bye')\n")
        environment = dict(os.environ, XDG_DATA_HOME=str(tmp_path / "data"))
        script = textwrap.dedent(
            f"""
            from pathlib import Path
            from python_canvas.core.files import move_to_trash
            move_to_trash(Path({str(target)!r}))
            """
        )
        subprocess.run([sys.executable, "-c", script], check=True, env=environment)
        assert not target.exists()
        trashed = list((tmp_path / "data" / "Trash" / "files").iterdir())
        assert [p.name for p in trashed] == ["gone.py"]

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows Recycle Bin")
    def test_real_recycle_bin_on_windows(self, tmp_path):
        target = files.create_file(tmp_path, "gone.py")
        try:
            files.move_to_trash(target)
        except files.FileOperationError as error:
            assert target.exists()  # nothing is lost when the Recycle Bin can't be used
            pytest.skip(f"Recycle Bin not available on this machine: {error}")
        assert not target.exists()


class TestTextFiles:
    def test_round_trip_keeps_windows_line_endings_and_bom(self, tmp_path):
        path = tmp_path / "notes.txt"
        path.write_bytes(b"\xef\xbb\xbfone\r\ntwo\r\n")
        text_file = files.read_text_file(path)
        assert text_file.text == "one\ntwo\n"
        assert text_file.newline == "\r\n" and text_file.bom
        files.write_text_file(path, text_file.text + "three\n", text_file.newline, text_file.bom)
        assert path.read_bytes() == b"\xef\xbb\xbfone\r\ntwo\r\nthree\r\n"

    def test_write_leaves_no_temporary_files(self, tmp_path):
        path = tmp_path / "main.py"
        files.write_text_file(path, "print('hi')\n")
        files.write_text_file(path, "print('hello')\n")
        assert [p.name for p in tmp_path.iterdir()] == ["main.py"]
        assert path.read_text(encoding="utf-8") == "print('hello')\n"

    def test_non_english_text_is_saved_as_utf8(self, tmp_path):
        path = tmp_path / "hello.py"
        files.write_text_file(path, 'print("مرحبا 👋")\n')
        assert files.read_text_file(path).text == 'print("مرحبا 👋")\n'

    def test_binary_files_are_refused(self, tmp_path):
        path = tmp_path / "picture.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
        with pytest.raises(files.NotTextFileError):
            files.read_text_file(path)

    def test_disk_stamp_changes_when_the_file_changes(self, tmp_path):
        path = tmp_path / "a.txt"
        path.write_text("one")
        first = files.disk_stamp(path)
        path.write_text("one two")
        assert files.disk_stamp(path) != first
        path.unlink()
        assert files.disk_stamp(path) is None
