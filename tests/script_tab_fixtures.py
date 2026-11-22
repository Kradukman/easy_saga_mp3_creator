"""Fixtures of test_script_tab.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.script_tab import ScriptTab

SCRIPT_WITH_SCENES_TEXT = "\n".join(
    ["SEQUENCE 01", "Tyfus - Bien dormi.", "Thuna - Ah oui.", "Tyfus - On y va ?", "[Bruitage de porte]", ""]
    + ["SEQUENCE 02"]
    + [f"Thuna - Réplique {number}." for number in range(60)]
)


def _open_script_with_scenes(qtbot, tmp_path: Path) -> ScriptTab:
    """A Script tab showing a two-scene script, loading finished."""
    script_path = tmp_path / "scenes.txt"
    script_path.write_text(SCRIPT_WITH_SCENES_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.resize(1000, 600)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.scene_panel.scene_list.count() == 2)
    _show_original(qtbot, script_tab)  # lines as in the file
    return script_tab


def _show_original(qtbot, script_tab: ScriptTab) -> None:
    """Esc (read view), then right-click ▸ Show original: the text as in the file, colored by type."""
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)
    script_tab.show_original_action.trigger()


EDIT_SCRIPT_TEXT = "\n".join(
    ["NELI -- Par ici !", "(Explosions)", "KERGAN -- Vite !"] + ["NELI -- Go.", "KERGAN -- Ok."] * 2
)


def _open_edit_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "hangar.txt"
    script_path.write_text(EDIT_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText() == EDIT_SCRIPT_TEXT)
    return script_tab


CHARACTERS_SCRIPT_TEXT = "\n".join(
    [
        "SEQUENCE 01",
        "Joe - Bonjour.",
        "Lala - Salut Joe.",
        "Joe - On y va ?",
        "Lala - Allez.",
        "Joe - Encore ?",
        "Lala - Oui.",
        "Joe + Lala - Oh no, not that !",
        "Coquelicod - Moi aussi.",
        "Coquelicod - Encore.",
        "Coquelicot - Toujours.",
        "Tous - Hourra !",
    ]
)


def _open_characters_script(qtbot, tmp_path: Path) -> ScriptTab:
    script_path = tmp_path / "characters.txt"
    script_path.write_text(CHARACTERS_SCRIPT_TEXT, encoding="utf-8")
    script_tab = ScriptTab()
    qtbot.addWidget(script_tab)
    script_tab.loading.open_script_file(script_path)
    qtbot.waitUntil(lambda: script_tab.script_text_view.toPlainText().startswith("SEQUENCE"))
    script_tab.view_selector.view_buttons["character"].click()
    return script_tab


def _list_cue_texts(script_tab: ScriptTab) -> list[str]:
    return [
        element.text
        for element in script_tab.script_editor.get_elements()
        if element.element_type == ScriptElementType.CHARACTER
    ]


def _find_menu_action(menu: QMenu, text: str):
    for action in menu.actions():
        if action.text() == text:
            return action
        if action.menu() is not None and (sub_action := _find_menu_action(action.menu(), text)) is not None:
            return sub_action
    return None


def _select_characters(script_tab: ScriptTab, character_names: list[str]) -> None:
    """Cmd-click (Ctrl-click) on each name, in this order."""
    character_list = script_tab.character_panel.character_list
    for character_name in character_names:
        character_item = character_list.findItems(character_name, Qt.MatchFlag.MatchExactly)[0]
        character_list.selectionModel().select(
            character_list.indexFromItem(character_item), QItemSelectionModel.SelectionFlag.Select
        )
