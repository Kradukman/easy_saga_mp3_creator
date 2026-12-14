"""Tests of ui/common/save_path_dialog.py: the path chosen gets its extension, a cancel gives None."""

from PySide6.QtWidgets import QFileDialog, QWidget

from easy_saga.ui.common.save_path_dialog import ask_save_path


def test_the_chosen_path_gets_its_extension_and_a_cancel_gives_none(qtbot, monkeypatch, tmp_path):
    parent = QWidget()
    qtbot.addWidget(parent)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: (str(tmp_path / "Ep 1.5"), ""))
    assert ask_save_path(parent, "Save", tmp_path, "Reaper projects (*.rpp)", ".rpp") == tmp_path / "Ep 1.5.rpp"

    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: ("", ""))
    assert ask_save_path(parent, "Save", tmp_path, "Reaper projects (*.rpp)", ".rpp") is None
