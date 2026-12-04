"""Edit and Mix ▸ Characters' Plugins panel: categories, search, and plugins dragged or double-clicked."""

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest

from easy_saga.ui.common.reaper.reaper_settings import REAPER_RESOURCE_FOLDER_SETTING
from easy_saga.ui.episode.montage.plugin_catalog_panel import (
    PLUGINS_MIME_TYPE,
    PluginCatalogPanel,
    decode_plugins,
)
from reaper_plugins_fixtures import write_resource_folder


def build_catalog_panel(qtbot, tmp_path) -> PluginCatalogPanel:
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(write_resource_folder(tmp_path / "REAPER")))
    panel = PluginCatalogPanel()
    qtbot.addWidget(panel)
    panel.load_catalog()
    return panel


def _shown_names(panel: PluginCatalogPanel) -> list[str]:
    return [row[0] for row in panel.plugins_table.list_shown_rows()]


def test_the_categories_list_kinds_developers_and_tags_and_narrow_the_plugins(qtbot, tmp_path):
    panel = build_catalog_panel(qtbot, tmp_path)
    labels = [panel.categories_list.item(row).text() for row in range(panel.categories_list.count())]

    assert labels[:5] == ["All plugins", "VST", "VST3", "AU", "JS"]
    assert "Developers" in labels and "Cockos" in labels and "Categories" in labels and "EQ" in labels
    assert len(_shown_names(panel)) == 6

    (eq_item,) = panel.categories_list.findItems("EQ", Qt.MatchFlag.MatchExactly)
    panel.categories_list.setCurrentItem(eq_item)
    assert _shown_names(panel) == ["ReaEQ", "ReaFir (FFT EQ+Dynamics Processor)"]
    panel.search_field.setText("fir")
    assert _shown_names(panel) == ["ReaFir (FFT EQ+Dynamics Processor)"]


def test_a_dragged_plugin_carries_what_finds_it_again_and_a_double_click_offers_it(qtbot, tmp_path):
    panel = build_catalog_panel(qtbot, tmp_path)
    reaeq = next(plugin for plugin in panel.plugins_table.rows if plugin.name == "ReaEQ")
    activated = []
    panel.plugin_activated.connect(activated.append)

    mime_data = panel.plugins_table.row_drag.build_mime_data([reaeq])
    panel.plugins_table.row_activated.emit(reaeq)

    assert decode_plugins(bytes(mime_data.data(PLUGINS_MIME_TYPE))) == [reaeq]
    assert activated == [reaeq]


def test_without_reapers_folder_a_hint_and_a_button_to_choose_it(qtbot, tmp_path):
    QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, str(tmp_path / "nowhere"))
    panel = PluginCatalogPanel()
    qtbot.addWidget(panel)
    panel.load_catalog()

    assert not panel.folder_hint_label.isHidden() and not panel.choose_folder_button.isHidden()
    assert "nowhere" in panel.folder_hint_label.text()


def test_a_double_click_offers_a_plugin_once(qtbot, tmp_path):
    panel = build_catalog_panel(qtbot, tmp_path)
    panel.resize(700, 400)
    panel.show()
    activated = []
    panel.plugin_activated.connect(activated.append)
    view = panel.plugins_table.view
    cell_center = view.visualRect(panel.plugins_table.proxy_model.index(0, 0)).center()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=cell_center)  # a double-click's first click
    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=cell_center)

    assert len(activated) == 1
