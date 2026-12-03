"""Montage ▸ Characters' effects panel: choose the plugins of a character (or of one of its setups), as Reaper's
"Add FX" window does.

At the top a search (Esc empties it); then, side by side, the categories (All plugins, each kind: VST, VST3, AU, JS,
then the developers and the categories Reaper knows) and the plugins of the chosen category; at the bottom the
chosen row's plugins, in the order of the chain: Add (or a double-click, Enter), Remove, Move up, Move down. Every
change is told by `plugins_changed`; the owner saves it.

The plugins are those Reaper found on this computer (`core/common/reaper_plugins.py`), read from Reaper's resource
folder when the panel is first shown (Refresh reads them again). A folder that is not there: a hint and "Choose
Reaper's folder…" (remembered).
"""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QFont, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.common.reaper_plugins import (
    ALL_PLUGINS,
    CategoryGroup,
    PluginCatalog,
    PluginCategory,
    ReaperPlugin,
    find_reaper_resource_folder,
    read_plugin_catalog,
)
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.common.theme.style_state import set_text_role

REAPER_RESOURCE_FOLDER_SETTING = "reaper/resource_folder"
_CATEGORY_ROLE = Qt.ItemDataRole.UserRole
_PLUGINS_STRETCH = 3  # the plugins' list is three times as wide as the categories'
_CATALOG_STRETCH = 2  # the catalog twice as tall as the chosen row's chain


def read_reaper_resource_folder() -> Path:
    """Reaper's resource folder: the one the user chose, else where Reaper keeps it on this system."""
    chosen_folder = QSettings().value(REAPER_RESOURCE_FOLDER_SETTING, "", str)
    if chosen_folder:
        return Path(chosen_folder)
    return find_reaper_resource_folder(sys.platform, Path.home(), dict(os.environ))


class PluginPicker(QWidget):
    """Search, categories, plugins; then the chosen row's chain with Add, Remove, Move up, Move down."""

    plugins_changed = Signal(object)  # tuple[ReaperPlugin, ...]: the chain as the user left it

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog: PluginCatalog | None = None
        self._chain: tuple[ReaperPlugin, ...] = ()
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._show_plugins)
        self.categories_list = QListWidget()
        self.categories_list.currentItemChanged.connect(self._show_plugins)
        self.plugins_table = DataTable(self._build_plugin_columns(), row_key=lambda plugin: plugin)
        self.plugins_table.row_activated.connect(self._add_plugin)
        self.folder_hint_label = build_hint_label()
        self.choose_folder_button = QPushButton()
        self.choose_folder_button.clicked.connect(self._on_choose_folder_clicked)
        self.refresh_button = QPushButton()
        self.refresh_button.clicked.connect(self.load_catalog)
        self.chain_title_label = QLabel()
        set_text_role(self.chain_title_label, "section")
        self.target_hint_label = build_hint_label()
        self.chain_table = DataTable(self._build_plugin_columns(), row_key=lambda row: row[0])
        self.chain_table.row_activated.connect(lambda _row: self._remove_chosen())
        self._build_chain_buttons()
        self._lay_out()
        self.set_target("", None)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- What the owner gives ------------------------------------------------------

    def set_target(self, title: str, plugins: tuple[ReaperPlugin, ...] | None, hint: str = "") -> None:
        """The row whose chain is shown ("Joe ▸ Phone") and its plugins; None: the row cannot hold any (`hint` says
        why)."""
        self._chain = plugins or ()
        can_hold_plugins = plugins is not None
        self.chain_title_label.setText(self.tr("Plugins of {0}").format(title) if title else self.tr("Plugins"))
        self.target_hint_label.setText(hint)
        self.target_hint_label.setVisible(bool(hint))
        self.chain_table.setEnabled(can_hold_plugins)
        for button in (self.add_button, self.remove_button, self.move_up_button, self.move_down_button):
            button.setEnabled(can_hold_plugins)
        self._show_chain()

    def load_catalog(self) -> None:
        """Read the plugins Reaper found (again), keeping the chosen category when it still exists."""
        resource_folder = read_reaper_resource_folder()
        self._catalog = read_plugin_catalog(resource_folder)
        is_found = bool(self._catalog.plugins)
        self.folder_hint_label.setVisible(not is_found)
        self.choose_folder_button.setVisible(not is_found)
        self.folder_hint_label.setText(
            self.tr("No plugin found in Reaper's folder ({0}). Is Reaper installed? Choose its folder.").format(
                resource_folder
            )
        )
        self._show_categories()

    def retranslate(self) -> None:
        self.search_field.setPlaceholderText(self.tr("Search a plugin"))
        self.choose_folder_button.setText(self.tr("Choose Reaper's folder…"))
        self.refresh_button.setText(self.tr("Refresh"))
        self.refresh_button.setToolTip(self.tr("Read the plugins Reaper found again (after a new install or scan)"))
        self.add_button.setText(self.tr("Add"))
        self.remove_button.setText(self.tr("Remove"))
        self.move_up_button.setText(self.tr("Move up"))
        self.move_down_button.setText(self.tr("Move down"))
        if self._catalog is not None:
            self._show_categories()

    def showEvent(self, event: QShowEvent) -> None:
        """The plugins are read when the panel is first shown (not when the episode opens)."""
        super().showEvent(event)
        if self._catalog is None:
            self.load_catalog()

    # ----- The catalog -----------------------------------------------------------------

    def _build_plugin_columns(self) -> list[TableColumn]:
        def plugin_of(row: object) -> ReaperPlugin:
            return row[1] if isinstance(row, tuple) else row  # a chain row is (position, plugin)

        return [
            TableColumn(title=lambda: self.tr("Plugin"), text=lambda row: plugin_of(row).name),
            TableColumn(title=lambda: self.tr("Developer"), text=lambda row: plugin_of(row).developer),
            TableColumn(title=lambda: self.tr("Kind"), text=lambda row: plugin_of(row).kind.value),
        ]

    def _show_categories(self) -> None:
        chosen_category = self._get_chosen_category()
        self.categories_list.blockSignals(True)
        self.categories_list.clear()
        group_titles = {
            CategoryGroup.DEVELOPER: self.tr("Developers"),
            CategoryGroup.CATEGORY: self.tr("Categories"),
        }
        shown_group = None
        for category in self._catalog.list_categories() if self._catalog else [ALL_PLUGINS]:
            if category.group in group_titles and category.group != shown_group:
                self.categories_list.addItem(_build_group_title(group_titles[category.group]))
                shown_group = category.group
            category_item = QListWidgetItem(self._get_category_label(category))
            category_item.setData(_CATEGORY_ROLE, category)
            self.categories_list.addItem(category_item)
            if category == chosen_category:
                self.categories_list.setCurrentItem(category_item)
        if self.categories_list.currentItem() is None:
            self.categories_list.setCurrentRow(0)
        self.categories_list.blockSignals(False)
        self._show_plugins()

    def _get_category_label(self, category: PluginCategory) -> str:
        if category.group == CategoryGroup.ALL:
            return self.tr("All plugins")
        return category.value

    def _get_chosen_category(self) -> PluginCategory:
        current_item = self.categories_list.currentItem()
        category = current_item.data(_CATEGORY_ROLE) if current_item is not None else None
        return category or ALL_PLUGINS

    def _show_plugins(self) -> None:
        if self._catalog is None:
            return
        self.plugins_table.set_rows(self._catalog.filter_plugins(self._get_chosen_category(), self.search_field.text()))

    def _on_choose_folder_clicked(self) -> None:
        chosen_folder = QFileDialog.getExistingDirectory(
            self, self.tr("Choose Reaper's folder"), str(read_reaper_resource_folder())
        )
        if chosen_folder:
            QSettings().setValue(REAPER_RESOURCE_FOLDER_SETTING, chosen_folder)
            self.load_catalog()

    # ----- The chain ---------------------------------------------------------------------

    def _build_chain_buttons(self) -> None:
        self.add_button = QPushButton()
        self.add_button.clicked.connect(lambda: self._add_plugin(self.plugins_table.chosen_row))
        self.remove_button = QPushButton()
        self.remove_button.clicked.connect(self._remove_chosen)
        self.move_up_button = QPushButton()
        self.move_up_button.clicked.connect(lambda: self._move_chosen(-1))
        self.move_down_button = QPushButton()
        self.move_down_button.clicked.connect(lambda: self._move_chosen(1))

    def _show_chain(self, chosen_position: int | None = None) -> None:
        self.chain_table.set_rows(list(enumerate(self._chain)))
        if chosen_position is not None:
            self.chain_table.choose_row_by_key(chosen_position)

    def _add_plugin(self, plugin: ReaperPlugin | None) -> None:
        if plugin is None or not self.add_button.isEnabled():
            return
        self._change_chain((*self._chain, plugin), len(self._chain))

    def _remove_chosen(self) -> None:
        position = self._get_chosen_position()
        if position is not None:
            self._change_chain(self._chain[:position] + self._chain[position + 1 :], None)

    def _move_chosen(self, step: int) -> None:
        position = self._get_chosen_position()
        if position is None or not 0 <= position + step < len(self._chain):
            return
        chain = list(self._chain)
        chain[position], chain[position + step] = chain[position + step], chain[position]
        self._change_chain(tuple(chain), position + step)

    def _get_chosen_position(self) -> int | None:
        chosen_row = self.chain_table.chosen_row
        return chosen_row[0] if chosen_row is not None else None

    def _change_chain(self, chain: tuple[ReaperPlugin, ...], chosen_position: int | None) -> None:
        self._chain = chain
        self._show_chain(chosen_position)
        self.plugins_changed.emit(chain)

    def _lay_out(self) -> None:
        catalog_row = QHBoxLayout()  # the categories beside their plugins, as in Reaper's "Add FX" window
        catalog_row.addWidget(self.categories_list, stretch=1)
        catalog_row.addWidget(self.plugins_table, stretch=_PLUGINS_STRETCH)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search_field, stretch=1)
        search_row.addWidget(self.refresh_button)
        buttons_row = QHBoxLayout()
        for button in (self.add_button, self.remove_button, self.move_up_button, self.move_down_button):
            buttons_row.addWidget(button)
        buttons_row.addStretch(1)
        picker_layout = QVBoxLayout(self)
        picker_layout.setContentsMargins(0, 0, 0, 0)
        picker_layout.addLayout(search_row)
        picker_layout.addWidget(self.folder_hint_label)
        picker_layout.addWidget(self.choose_folder_button, alignment=Qt.AlignmentFlag.AlignLeft)
        picker_layout.addLayout(catalog_row, stretch=_CATALOG_STRETCH)
        picker_layout.addWidget(self.chain_title_label)
        picker_layout.addWidget(self.target_hint_label)
        picker_layout.addLayout(buttons_row)
        picker_layout.addWidget(self.chain_table, stretch=1)


def _build_group_title(title: str) -> QListWidgetItem:
    """A title between the categories ("Developers"): bold, not choosable."""
    title_item = QListWidgetItem(title)
    title_font = QFont(title_item.font())
    title_font.setBold(True)
    title_item.setFont(title_font)
    title_item.setFlags(Qt.ItemFlag.NoItemFlags)
    return title_item
