"""Montage ▸ Characters' effects panel: categories, search, and the chosen row's chain."""

from PySide6.QtCore import QSettings, Qt

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.ui.episode.montage.plugin_picker import REAPER_RESOURCE_FOLDER_SETTING, PluginPicker
from reaper_plugins_fixtures import write_resource_folder

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")


def _build_picker(qtbot, tmp_path) -> PluginPicker:
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_resource_folder(tmp_path / "REAPER")))
    picker = PluginPicker()
    qtbot.addWidget(picker)
    picker.load_catalog()
    return picker


def _shown_names(picker: PluginPicker) -> list[str]:
    return [row[0] for row in picker.plugins_table.list_shown_rows()]


def _choose_category(picker: PluginPicker, label: str) -> None:
    (item,) = picker.categories_list.findItems(label, Qt.MatchFlag.MatchExactly)
    picker.categories_list.setCurrentItem(item)


def test_the_categories_list_kinds_developers_and_tags_and_narrow_the_plugins(qtbot, tmp_path):
    picker = _build_picker(qtbot, tmp_path)
    labels = [picker.categories_list.item(row).text() for row in range(picker.categories_list.count())]

    assert labels[:5] == ["All plugins", "VST", "VST3", "AU", "JS"]
    assert "Developers" in labels and "Cockos" in labels and "Categories" in labels and "EQ" in labels
    assert len(_shown_names(picker)) == 6

    _choose_category(picker, "EQ")
    assert _shown_names(picker) == ["ReaEQ", "ReaFir (FFT EQ+Dynamics Processor)"]
    picker.search_field.setText("fir")
    assert _shown_names(picker) == ["ReaFir (FFT EQ+Dynamics Processor)"]


def test_plugins_are_added_moved_and_removed_in_the_chain(qtbot, tmp_path):
    picker = _build_picker(qtbot, tmp_path)
    picker.set_target("Joe", ())
    chains = []
    picker.plugins_changed.connect(chains.append)
    by_name = {plugin.name: plugin for plugin in picker.plugins_table.rows}

    picker.plugins_table.row_activated.emit(by_name["ReaEQ"])  # a double-click adds it
    picker.plugins_table.choose_row_by_key(by_name["AUDelay"])
    picker.add_button.click()
    picker.move_up_button.click()  # AUDelay, the one just added, goes first
    picker.chain_table.choose_row_by_key(1)
    picker.remove_button.click()

    assert [[plugin.name for plugin in chain] for chain in chains] == [
        ["ReaEQ"],
        ["ReaEQ", "AUDelay"],
        ["AUDelay", "ReaEQ"],
        ["AUDelay"],
    ]
    assert picker.chain_title_label.text() == "Plugins of Joe"


def test_a_row_that_cannot_hold_plugins_says_why_and_adds_nothing(qtbot, tmp_path):
    picker = _build_picker(qtbot, tmp_path)
    chains = []
    picker.plugins_changed.connect(chains.append)

    picker.set_target("Joe", None, "The normal voice uses the plugins of Joe's own row.")
    picker.plugins_table.row_activated.emit(picker.plugins_table.rows[0])

    assert chains == [] and not picker.add_button.isEnabled()
    assert not picker.target_hint_label.isHidden()


def test_without_reapers_folder_a_hint_and_a_button_to_choose_it(qtbot, tmp_path):
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(tmp_path / "nowhere"))
    picker = PluginPicker()
    qtbot.addWidget(picker)
    picker.load_catalog()

    assert not picker.folder_hint_label.isHidden() and not picker.choose_folder_button.isHidden()
    assert "nowhere" in picker.folder_hint_label.text()
    picker.set_target("Joe", (REAEQ,))
    assert [row[0] for row in picker.chain_table.list_shown_rows()] == ["ReaEQ"]
