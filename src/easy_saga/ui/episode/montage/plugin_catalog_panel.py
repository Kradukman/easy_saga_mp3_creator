"""Montage ▸ Characters' "Plugins" panel: the plugins installed for Reaper, to drag onto a character's list.

As Reaper's "Add FX" window: a search (Esc empties it) and Refresh at the top; then, side by side, the categories
(All plugins, each kind: VST, VST3, AU, JS, then the developers and the categories Reaper knows) and the plugins of
the chosen category. A plugin is dragged onto "Plugins of <character>" (`PLUGINS_MIME_TYPE`); a double-click or Enter
adds it at the end of that list (`plugin_activated`).

The plugins are those Reaper found on this computer (`core/common/reaper_plugins.py`), read from Reaper's resource
folder when the panel is first shown (Refresh reads them again). A folder without plugins: a hint and "Choose Reaper's
folder…" (remembered).
"""

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QFont, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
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
    PluginKind,
    ReaperPlugin,
    find_reaper_resource_folder,
    read_plugin_catalog,
)
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn

REAPER_RESOURCE_FOLDER_SETTING = "reaper/resource_folder"
PLUGINS_MIME_TYPE = "application/x-easy-saga-reaper-plugins"
_CATEGORY_ROLE = Qt.ItemDataRole.UserRole
_PLUGINS_STRETCH = 3  # the plugins' list is three times as wide as the categories'


def read_reaper_resource_folder() -> Path:
    """Reaper's resource folder: the one the user chose, else where Reaper keeps it on this system."""
    chosen_folder = QSettings().value(REAPER_RESOURCE_FOLDER_SETTING, "", str)
    if chosen_folder:
        return Path(chosen_folder)
    return find_reaper_resource_folder(sys.platform, Path.home(), dict(os.environ))


def encode_plugins(plugins: list[ReaperPlugin]) -> bytes:
    """Plugins as a drag carries them."""
    return json.dumps(
        [[plugin.kind.value, plugin.name, plugin.developer, plugin.key, plugin.uid] for plugin in plugins]
    ).encode("utf-8")


def decode_plugins(data: bytes) -> list[ReaperPlugin]:
    return [
        ReaperPlugin(PluginKind(kind), name, developer, key, uid)
        for kind, name, developer, key, uid in json.loads(data.decode("utf-8"))
    ]


class PluginCatalogPanel(QWidget):
    """Search, Refresh, the categories and the plugins Reaper found."""

    plugin_activated = Signal(object)  # ReaperPlugin double-clicked (or Enter): add it to the character's list

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog: PluginCatalog | None = None
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._show_plugins)
        self.refresh_button = QPushButton()
        self.refresh_button.clicked.connect(self.load_catalog)
        self.folder_hint_label = build_hint_label()
        self.choose_folder_button = QPushButton()
        self.choose_folder_button.clicked.connect(self._on_choose_folder_clicked)
        self.categories_list = QListWidget()
        self.categories_list.currentItemChanged.connect(self._show_plugins)
        self.plugins_table = DataTable(self._build_columns(), row_key=lambda plugin: plugin)
        self.plugins_table.row_activated.connect(self.plugin_activated)
        self.plugins_table.enable_row_drag(PLUGINS_MIME_TYPE, encode_plugins)
        self._lay_out()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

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
        self.plugins_table.setToolTip(self.tr("Drag a plugin onto the character's list (or double-click it)"))
        if self._catalog is not None:
            self._show_categories()

    def showEvent(self, event: QShowEvent) -> None:
        """The plugins are read when the panel is first shown (not when the episode opens)."""
        super().showEvent(event)
        if self._catalog is None:
            self.load_catalog()

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(title=lambda: self.tr("Plugin"), text=lambda plugin: plugin.name),
            TableColumn(title=lambda: self.tr("Developer"), text=lambda plugin: plugin.developer),
            TableColumn(title=lambda: self.tr("Kind"), text=lambda plugin: plugin.kind.value),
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

    def _lay_out(self) -> None:
        search_row = QHBoxLayout()
        search_row.addWidget(self.search_field, stretch=1)
        search_row.addWidget(self.refresh_button)
        catalog_row = QHBoxLayout()  # the categories beside their plugins, as in Reaper's "Add FX" window
        catalog_row.addWidget(self.categories_list, stretch=1)
        catalog_row.addWidget(self.plugins_table, stretch=_PLUGINS_STRETCH)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addLayout(search_row)
        panel_layout.addWidget(self.folder_hint_label)
        panel_layout.addWidget(self.choose_folder_button, alignment=Qt.AlignmentFlag.AlignLeft)
        panel_layout.addLayout(catalog_row, stretch=1)


def _build_group_title(title: str) -> QListWidgetItem:
    """A title between the categories ("Developers"): bold, not choosable."""
    title_item = QListWidgetItem(title)
    title_font = QFont(title_item.font())
    title_font.setBold(True)
    title_item.setFont(title_font)
    title_item.setFlags(Qt.ItemFlag.NoItemFlags)
    return title_item
