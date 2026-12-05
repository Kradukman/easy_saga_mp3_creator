"""Edit and Mix ▸ Characters' "Plugins of <character>" panel: the chosen row's plugins, in the order of the chain.

A plugin dragged from the "Plugins" panel lands where it is dropped (a line shows where); a row dragged inside the
list moves there. A plugin is removed by its ✕, by Delete (or Backspace), or by right-click ▸ Remove. Its Preset
cell opens its presets (`list_presets`, given by the owner): "Default" first, then the user's presets saved in Reaper,
then its factory presets (a JS effect's library, an AU's read from the plugin; "Factory preset" in their tooltip). A
VST3 has none.
A note says when the list is re-used from an earlier episode (a change makes it this episode's own), or why a row
cannot hold plugins. Every change is told by `plugins_changed`; the owner keeps it.
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QMimeData, QModelIndex, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QLabel, QMenu, QVBoxLayout, QWidget

from easy_saga.core.reaper.reaper_presets import ReaperPreset
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.montage.plugin_catalog_panel import PLUGINS_MIME_TYPE, decode_plugins

CHAIN_MIME_TYPE = "application/x-easy-saga-plugin-chain-position"
_REMOVE_MARK = "✕"
_SAVED_SETTINGS = object()  # the Preset list's entry for settings imported from a Reaper project: kept as they are
_REMOVE_COLUMN = 0
_ChainRow = tuple[int, ReaperPlugin]  # (position in the chain, the plugin)


class PluginChainPanel(QWidget):
    """The title, a note, and the chain's table (✕, Plugin, Developer, Kind, Preset), ordered by dragging."""

    plugins_changed = Signal(object)  # tuple[ReaperPlugin, ...]: the chain as the user left it

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chain: tuple[ReaperPlugin, ...] = ()
        self._can_hold_plugins = False
        # The presets Reaper saved for a plugin, by name (the owner gives where they are read).
        self.list_presets: Callable[[ReaperPlugin], list[ReaperPreset]] = lambda _plugin: []
        self.title_label = QLabel()
        set_text_role(self.title_label, "section")
        self.note_label = build_hint_label()
        self.chain_table = DataTable(self._build_columns(), row_key=lambda row: row[0], is_sortable=False)
        self.chain_table.add_row_actions = self._add_row_actions
        self.chain_table.view.clicked.connect(self._on_cell_clicked)
        self.chain_table.enable_row_drag(CHAIN_MIME_TYPE, lambda rows: str(rows[0][0]).encode("utf-8"))
        self.chain_table.enable_row_drop((PLUGINS_MIME_TYPE, CHAIN_MIME_TYPE), self._on_dropped)
        for key in (QKeySequence(QKeySequence.StandardKey.Delete), QKeySequence(Qt.Key.Key_Backspace)):
            remove_shortcut = QShortcut(key, self.chain_table.view)
            remove_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            remove_shortcut.activated.connect(self.remove_chosen)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addWidget(self.title_label)
        panel_layout.addWidget(self.note_label)
        panel_layout.addWidget(self.chain_table, stretch=1)
        self.set_target("", None)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_target(self, title: str, plugins: tuple[ReaperPlugin, ...] | None, note: str = "") -> None:
        """The row whose chain is shown ("Joe ▸ Phone") and its plugins; None: the row cannot hold any (`note` says
        why). `note` may also say where a re-used chain comes from."""
        self._chain = plugins or ()
        self._can_hold_plugins = plugins is not None
        self.title_label.setText(
            self.tr("Plugins of {0}").format(title) if title else self.tr("Plugins of a character")
        )
        self.note_label.setText(note)
        self.note_label.setVisible(bool(note))
        self.chain_table.setEnabled(self._can_hold_plugins)
        self._show_chain()

    def add_plugin(self, plugin: ReaperPlugin, position: int | None = None) -> None:
        """Insert a plugin at `position` (at the end when None)."""
        if not self._can_hold_plugins:
            return
        insert_position = len(self._chain) if position is None else position
        chain = list(self._chain)
        chain.insert(insert_position, plugin)
        self._change_chain(tuple(chain), insert_position)

    def remove_chosen(self) -> None:
        chosen_row = self.chain_table.chosen_row
        if chosen_row is not None:
            self._remove_at(chosen_row[0])

    def retranslate(self) -> None:
        self.chain_table.setToolTip(
            self.tr("Drag plugins here from the Plugins panel; drag a row to move it; Delete removes it")
        )

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(  # first: the last column stretches, this one keeps the width of its mark
                title=lambda: "",
                text=lambda _row: _REMOVE_MARK,
                tooltip=lambda _row: self.tr("Remove (Delete)"),
                alignment=Qt.AlignmentFlag.AlignCenter,
            ),
            TableColumn(title=lambda: self.tr("Plugin"), text=lambda row: row[1].name),
            TableColumn(title=lambda: self.tr("Developer"), text=lambda row: row[1].developer),
            TableColumn(title=lambda: self.tr("Kind"), text=lambda row: row[1].kind.value),
            TableColumn(
                title=lambda: self.tr("Preset"),
                text=lambda row: self._describe_preset(row[1]),
                is_italic=lambda row: not row[1].preset_name or bool(row[1].chunk_lines),
                choices=ColumnChoices(
                    title=lambda: self.tr("Preset"), list_choices=self._list_preset_choices, choose=self._choose_preset
                ),
            ),
        ]

    def _describe_preset(self, plugin: ReaperPlugin) -> str:
        """The preset's name; the settings imported from a Reaper project (with the preset they started from)."""
        if plugin.chunk_lines:
            saved_text = self.tr("Settings from Reaper")
            return f"{saved_text} ({plugin.preset_name})" if plugin.preset_name else saved_text
        return plugin.preset_name or self.tr("Default")

    def _list_preset_choices(self, row: _ChainRow) -> list[Choice]:
        """The settings imported from Reaper (when there are), Default, then the plugin's presets (the user's, then the
        factory ones)."""
        plugin = row[1]
        has_saved_settings = bool(plugin.chunk_lines)
        choices = (
            [Choice(self._describe_preset(plugin), _SAVED_SETTINGS, is_current=True)] if has_saved_settings else []
        )
        choices.append(Choice(self.tr("Default"), "", is_current=not has_saved_settings and not plugin.preset_name))
        choices.extend(
            Choice(
                preset.name,
                preset.name,
                is_current=not has_saved_settings and preset.name == plugin.preset_name,
                tooltip=self.tr("Factory preset") if preset.is_factory else "",
            )
            for preset in self.list_presets(plugin)
        )
        if plugin.kind == PluginKind.VST3:
            choices.append(
                Choice(
                    self.tr("Presets: not for VST3 plugins yet"),
                    None,
                    is_enabled=False,
                    tooltip=self.tr("A VST3 keeps its presets in another form"),
                )
            )
        return choices

    def _choose_preset(self, row: _ChainRow, preset_name: str | None) -> None:
        """Default or a preset (the settings imported from Reaper, if any, are dropped)."""
        plugin = row[1]
        if preset_name is None or preset_name is _SAVED_SETTINGS:
            return
        if preset_name == plugin.preset_name and not plugin.chunk_lines:
            return
        chain = list(self._chain)
        chain[row[0]] = replace(plugin, preset_name=preset_name, chunk_lines=())
        self._change_chain(tuple(chain), row[0])

    def _show_chain(self, chosen_position: int | None = None) -> None:
        rows: list[_ChainRow] = list(enumerate(self._chain))
        self.chain_table.set_rows(rows)
        if chosen_position is not None:
            self.chain_table.choose_row_by_key(chosen_position)

    def _on_cell_clicked(self, proxy_index: QModelIndex) -> None:
        """A click on a row's ✕ removes it."""
        row = self.chain_table.get_row_at(proxy_index)
        if row is not None and proxy_index.column() == _REMOVE_COLUMN:
            self._remove_at(row[0])

    def _add_row_actions(self, row_menu: QMenu, row: _ChainRow) -> None:
        remove_action = row_menu.addAction(self.tr("Remove"))
        remove_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Delete))
        remove_action.triggered.connect(lambda: self._remove_at(row[0]))

    def _on_dropped(self, mime_data: QMimeData, position: int) -> None:
        """Plugins from the Plugins panel are inserted there; a row of the list moves there."""
        if not self._can_hold_plugins:
            return
        if mime_data.hasFormat(CHAIN_MIME_TYPE):
            self._move(int(bytes(mime_data.data(CHAIN_MIME_TYPE)).decode("utf-8")), position)
            return
        for offset, plugin in enumerate(decode_plugins(bytes(mime_data.data(PLUGINS_MIME_TYPE)))):
            self.add_plugin(plugin, position + offset)

    def _move(self, from_position: int, to_position: int) -> None:
        """Move a plugin to an insertion position (counted before it is taken out)."""
        if not 0 <= from_position < len(self._chain) or to_position in (from_position, from_position + 1):
            return
        chain = list(self._chain)
        plugin = chain.pop(from_position)
        new_position = to_position - 1 if to_position > from_position else to_position
        chain.insert(new_position, plugin)
        self._change_chain(tuple(chain), new_position)

    def _remove_at(self, position: int) -> None:
        if self._can_hold_plugins and 0 <= position < len(self._chain):
            self._change_chain(self._chain[:position] + self._chain[position + 1 :], None)

    def _change_chain(self, chain: tuple[ReaperPlugin, ...], chosen_position: int | None) -> None:
        self._chain = chain
        self._show_chain(chosen_position)
        self.plugins_changed.emit(chain)
