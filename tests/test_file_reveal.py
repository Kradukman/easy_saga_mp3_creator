"""Showing a file in the computer's file manager: Finder, File Explorer, or the folder on Linux."""

from pathlib import Path

import pytest
from PySide6.QtCore import QProcess
from PySide6.QtGui import QDesktopServices

from easy_saga.ui.common import file_reveal
from easy_saga.ui.common.file_reveal import get_reveal_action_text, reveal_in_file_manager


@pytest.mark.parametrize(
    ("platform", "text"),
    [("darwin", "Show in Finder"), ("win32", "Show in File Explorer"), ("linux", "Show in folder")],
)
def test_the_entry_is_named_after_the_computers_file_manager(monkeypatch, platform, text):
    monkeypatch.setattr(file_reveal.sys, "platform", platform)
    assert get_reveal_action_text() == text


@pytest.mark.parametrize(
    ("platform", "command"),
    [("darwin", ("open", ["-R", "{path}"])), ("win32", ("explorer", ["/select,{path}"]))],
)
def test_finder_and_file_explorer_show_the_file_selected(monkeypatch, tmp_path, platform, command):
    file_path = tmp_path / "Episode 1.rpp"
    file_path.write_text("", encoding="utf-8")
    started = []
    monkeypatch.setattr(file_reveal.sys, "platform", platform)
    monkeypatch.setattr(
        QProcess, "startDetached", lambda program, arguments: started.append((program, arguments)) or (True, 1)
    )

    assert reveal_in_file_manager(file_path)
    program, arguments = command
    assert started == [(program, [argument.format(path=file_path) for argument in arguments])]


def test_on_linux_and_for_a_folder_the_folder_is_opened(monkeypatch, tmp_path):
    file_path = tmp_path / "Episode 1.rpp"
    file_path.write_text("", encoding="utf-8")
    opened = []
    monkeypatch.setattr(file_reveal.sys, "platform", "linux")
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(Path(url.toLocalFile())) or True)

    assert reveal_in_file_manager(file_path) and reveal_in_file_manager(tmp_path)
    assert opened == [tmp_path, tmp_path]
