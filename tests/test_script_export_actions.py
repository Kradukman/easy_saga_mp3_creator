"""Exporting a script: the format offered, the whole script, chosen scenes or one character's dialog, Fountain
and PDF."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFileDialog

from easy_saga.core.episode.script.editing.script_export import CharacterExportMode
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.script_export_dialog import ScriptExportDialog
from easy_saga.ui.episode.script.script_tab import ScriptTab
from script_tab_fixtures import (
    _open_edit_script,
    _open_script_with_scenes,
)


def test_export_writes_fountain_and_importing_it_keeps_the_types(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Start)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Down)
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.Down)  # "(Explosions)" line
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Tab)  # Indication -> Sound design
    edited_elements = script_tab.script_editor.get_elements()
    fountain_path = tmp_path / "hangar.fountain"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "hangar"), ""))

    assert script_tab.export_actions.export_fountain()  # also takes the last typed change into account

    assert fountain_path.is_file() and script_tab.get_episode().export_path == str(fountain_path)
    imported_script_tab = ScriptTab()
    qtbot.addWidget(imported_script_tab)
    imported_script_tab.loading.open_script_file(fountain_path)
    qtbot.waitUntil(lambda: imported_script_tab.script_text_view.toPlainText().startswith("NELI\n"))
    assert imported_script_tab.script_editor.get_elements() == edited_elements
    assert edited_elements[2].element_type == ScriptElementType.SOUND_DESIGN


def _export_with(monkeypatch, export_path: Path, configure_dialog) -> list:
    """The export dialog is set by `configure_dialog` and accepted; the file goes to `export_path`."""
    seen_choices = []

    def fake_exec(dialog: ScriptExportDialog) -> bool:
        configure_dialog(dialog)
        seen_choices.append(dialog.get_choice())
        return True

    monkeypatch.setattr(ScriptExportDialog, "exec", fake_exec)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(export_path), ""))
    return seen_choices


def _choose_format(dialog: ScriptExportDialog, file_format: str) -> None:
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData(file_format))


def test_the_export_opens_on_the_format_of_the_imported_file(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)  # imported from a .txt file
    export_path = tmp_path / "episode.txt"
    seen_choices = _export_with(monkeypatch, export_path, lambda dialog: None)

    assert script_tab.export_actions.open_export_dialog()

    assert seen_choices[0].file_format == "txt"
    assert "SEQUENCE 01" in export_path.read_text(encoding="utf-8")


def test_chosen_scenes_are_exported_as_fountain(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "scene 2.fountain"

    def choose_scene_2_as_fountain(dialog: ScriptExportDialog) -> None:
        dialog.preselect_scenes([1])
        _choose_format(dialog, "fountain")

    _export_with(monkeypatch, export_path, choose_scene_2_as_fountain)

    assert script_tab.export_actions.open_export_dialog()

    exported_text = export_path.read_text(encoding="utf-8")
    assert "SEQUENCE 02" in exported_text and "SEQUENCE 01" not in exported_text


def test_a_character_s_dialog_only_is_exported(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "tyfus.fountain"

    def choose_tyfus_dialog_only(dialog: ScriptExportDialog) -> None:
        dialog.preselect_character("Tyfus")
        dialog.mode_radios[CharacterExportMode.DIALOG_ONLY].setChecked(True)
        _choose_format(dialog, "fountain")

    _export_with(monkeypatch, export_path, choose_tyfus_dialog_only)
    assert script_tab.export_actions.open_export_dialog()

    exported_lines = [line for line in export_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert exported_lines == ["!Bien dormi.", "!On y va ?"]  # plain paragraphs: forced action in Fountain


def test_the_whole_script_is_exported_as_pdf(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    export_path = tmp_path / "episode.pdf"
    _export_with(monkeypatch, export_path, lambda dialog: _choose_format(dialog, "pdf"))

    assert script_tab.export_actions.open_export_dialog()

    assert export_path.read_bytes().startswith(b"%PDF")


def test_export_these_scenes_goes_straight_to_the_file_and_the_character_export_asks(qtbot, tmp_path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    seen_choices = _export_with(monkeypatch, tmp_path / "export.fountain", lambda dialog: None)
    scene_list = script_tab.scene_panel.scene_list
    scene_list.item(0).setSelected(True)
    scene_list.item(1).setSelected(True)

    script_tab.scene_panel.export_action.trigger()  # navigator: Export these scenes…: no export popup
    assert seen_choices == []
    exported_text = (tmp_path / "export.fountain").read_text(encoding="utf-8")  # the extension gives the format
    assert "SEQUENCE 01" in exported_text and "SEQUENCE 02" in exported_text

    script_tab.character_overview.character_export_requested.emit("Thuna")  # how to export: still asked
    assert [(choice.kind, choice.character_name) for choice in seen_choices] == [("character", "Thuna")]


def test_export_these_scenes_takes_the_format_of_the_chosen_file_type(qtbot, tmp_path: Path, monkeypatch):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    offered_filters = []

    def choose_pdf_type(_parent, _title, _proposed_path, file_filters):
        offered_filters.append(file_filters)
        return str(tmp_path / "scenes"), "PDF files (*.pdf)"  # no extension typed

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose_pdf_type)
    assert script_tab.export_actions.export_scenes([0])

    assert offered_filters[0].split(";;")[:2] == [
        "Text files (*.txt)",
        "PDF files (*.pdf)",
    ]  # the imported format first
    assert (tmp_path / "scenes.pdf").read_bytes().startswith(b"%PDF")
