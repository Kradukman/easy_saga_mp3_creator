"""Montage ▸ Characters' "Plugins of <character>": plugins dropped at a place, moved by dragging, removed."""

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.ui.episode.montage.plugin_catalog_panel import PLUGINS_MIME_TYPE, encode_plugins
from easy_saga.ui.episode.montage.plugin_chain_panel import CHAIN_MIME_TYPE, PluginChainPanel

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
METER = ReaperPlugin(PluginKind.JS, "Loudness Meter", "Cockos", "analysis/loudness_meter")


def _build_panel(qtbot, plugins=(REAEQ, DELAY)) -> tuple[PluginChainPanel, list]:
    panel = PluginChainPanel()
    qtbot.addWidget(panel)
    panel.set_target("Joe", plugins)
    chains = []
    panel.plugins_changed.connect(chains.append)
    return panel, chains


def _names(chain) -> list[str]:
    return [plugin.name for plugin in chain]


def test_a_plugin_dropped_from_the_plugins_panel_lands_where_it_is_dropped(qtbot):
    panel, chains = _build_panel(qtbot)
    mime_data = QMimeData()
    mime_data.setData(PLUGINS_MIME_TYPE, encode_plugins([METER]))

    panel._on_dropped(mime_data, 1)

    assert [_names(chain) for chain in chains] == [["ReaEQ", "Loudness Meter", "AUDelay"]]


def test_a_row_dragged_down_or_up_moves_there(qtbot):
    panel, chains = _build_panel(qtbot, (REAEQ, DELAY, METER))
    first_row = QMimeData()
    first_row.setData(CHAIN_MIME_TYPE, b"0")
    last_row = QMimeData()
    last_row.setData(CHAIN_MIME_TYPE, b"2")

    panel._on_dropped(first_row, 3)  # ReaEQ dropped below the last row
    panel._on_dropped(last_row, 0)  # then the last one (ReaEQ) dropped on top
    panel._on_dropped(first_row, 1)  # dropped where it is: nothing changes

    assert [_names(chain) for chain in chains] == [
        ["AUDelay", "Loudness Meter", "ReaEQ"],
        ["ReaEQ", "AUDelay", "Loudness Meter"],
    ]


def test_a_plugin_is_removed_by_its_cross_by_delete_or_by_its_menu(qtbot):
    panel, chains = _build_panel(qtbot, (REAEQ, DELAY, METER))
    table = panel.chain_table
    cross_index = table.view.model().index(0, len(table.columns) - 1)

    panel._on_cell_clicked(cross_index)
    panel.show()
    qtbot.waitExposed(panel)
    panel.activateWindow()
    table.choose_row_by_key(0)
    table.view.setFocus()
    qtbot.waitUntil(table.view.hasFocus)
    QTest.keySequence(table.view, QKeySequence(QKeySequence.StandardKey.Delete))
    assert len(chains) == 2, "Delete removes the chosen row"
    (remove_action,) = [action for action in table.build_row_menu(table.rows[0]).actions() if action.text() == "Remove"]
    remove_action.trigger()

    assert [_names(chain) for chain in chains] == [["AUDelay", "Loudness Meter"], ["Loudness Meter"], []]


def test_a_row_that_cannot_hold_plugins_says_why_and_takes_no_drop(qtbot):
    panel, chains = _build_panel(qtbot)
    panel.set_target("Joe", None, "The normal voice uses the plugins of Joe's own row.")
    mime_data = QMimeData()
    mime_data.setData(PLUGINS_MIME_TYPE, encode_plugins([METER]))

    panel._on_dropped(mime_data, 0)
    panel.add_plugin(METER)

    assert chains == [] and not panel.chain_table.isEnabled() and not panel.note_label.isHidden()


def test_the_list_keeps_the_users_order(qtbot):
    panel, _chains = _build_panel(qtbot, (REAEQ, DELAY))

    assert not panel.chain_table.view.isSortingEnabled()
    assert [row[0] for row in panel.chain_table.list_shown_rows()] == ["ReaEQ", "AUDelay"]
