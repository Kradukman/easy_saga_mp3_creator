"""Tests of core/reaper/reaper_install.py: where Reaper's program is, how a project is opened with it, whether it
runs."""

import subprocess
from pathlib import Path

from easy_saga.core.reaper import reaper_install
from easy_saga.core.reaper.reaper_install import build_open_command, find_default_reaper_program, is_reaper_running


def test_the_default_program_is_where_each_installer_puts_it(tmp_path):
    assert find_default_reaper_program("darwin", tmp_path, {}) == Path("/Applications/REAPER.app")
    windows_program = find_default_reaper_program("win32", tmp_path, {"ProgramFiles": "D:\\Programs"})
    assert windows_program == Path("D:\\Programs") / "REAPER (x64)" / "reaper.exe"
    assert find_default_reaper_program("linux", tmp_path, {}) == Path("/opt/REAPER/reaper")


def test_on_linux_a_program_installed_in_the_home_folder_comes_first(tmp_path):
    home_program = tmp_path / "opt" / "REAPER" / "reaper"
    home_program.parent.mkdir(parents=True)
    home_program.touch()

    assert find_default_reaper_program("linux", tmp_path, {}) == home_program


def test_a_macos_app_is_opened_by_open_and_a_program_directly(tmp_path):
    project_path = tmp_path / "Ep 1.rpp"

    assert build_open_command(Path("/Applications/REAPER.app"), project_path, "darwin") == (
        "open",
        ["-a", str(Path("/Applications/REAPER.app")), str(project_path)],
    )
    assert build_open_command(Path("/opt/REAPER/reaper"), project_path, "linux") == (
        str(Path("/opt/REAPER/reaper")),
        [str(project_path)],
    )


def test_running_cannot_be_told_without_a_process_list_command(monkeypatch):
    def fail(*_arguments, **_options):
        raise FileNotFoundError("pgrep")

    monkeypatch.setattr(subprocess, "run", fail)

    assert is_reaper_running() is None


def test_running_is_read_from_the_process_list(monkeypatch):
    monkeypatch.setattr(reaper_install.sys, "platform", "linux")
    monkeypatch.setattr(
        subprocess, "run", lambda *_arguments, **_options: subprocess.CompletedProcess([], returncode=0, stdout="")
    )

    assert is_reaper_running() is True
