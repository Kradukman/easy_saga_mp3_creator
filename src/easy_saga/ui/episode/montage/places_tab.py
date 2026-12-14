"""Edit and Mix ▸ Places: the plugins of each place of the script, in this episode.

A `PluginChainsTab` (the chosen row's plugins, the plugins to drag onto it, re-use from other episodes) whose list is
the script's places (`core/episode/montage/script_places.py`: its "Place and ambience" lines, the same place written
twice is one place), with how many lines name each. A place's plugins go in a container named after it, switched on
while the script is in that place, when Before generates the montage. A place keeps its plugins from episode to episode
by its name (case, accents and brackets ignored), when the setting lets the plugins be re-used.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu, QVBoxLayout, QWidget

from easy_saga.core.episode.montage.plugin_chains import build_place_target
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.plugin_chains_tab import ChosenRow, PluginChainsTab


class PlacesTab(PluginChainsTab):
    """The script's places, the chosen place's plugins, and the plugins to drag onto it."""

    def __init__(self, read_places: Callable[[], list[ScriptPlace]], chains: EpisodePluginChains) -> None:
        self._read_places = read_places
        self.places_table = DataTable(self._build_columns(), row_key=lambda place: place.key)
        self.places_table.add_row_actions = self._add_row_actions
        self.empty_label = build_hint_label()
        places_list = QWidget()
        list_layout = QVBoxLayout(places_list)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.addWidget(self.empty_label)
        list_layout.addWidget(self.places_table, stretch=1)
        super().__init__("montage.places", chains, places_list)
        self.places_table.row_chosen.connect(lambda _place: self.show_chosen_plugins())
        self.show_chosen_plugins()
        self._name_table()
        follow_changes(self, on_language_change=self._name_table)

    def _name_table(self) -> None:
        self.places_table.setAccessibleName(self.tr("Places of the script"))

    def refresh(self) -> None:
        """The places as the script has them now; the chosen place and its plugins shown again."""
        places = self._read_places()
        self.places_table.set_rows(places)
        self.empty_label.setText(
            ""
            if places
            else self.tr(
                'The script has no place yet: in Script, give a line the type "Place and ambience" (AMB) where a '
                "scene happens somewhere."
            )
        )
        self.empty_label.setVisible(not places)
        super().refresh()

    def get_chosen_row(self) -> ChosenRow:
        place = self.places_table.chosen_row
        if place is None:
            return ChosenRow(note=self.tr("Choose a place."))
        return ChosenRow(place.name, build_place_target(place.key))

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(title=lambda: self.tr("Place"), text=lambda place: place.name),
            TableColumn(
                title=lambda: self.tr("Lines"),
                text=lambda place: str(len(place.line_indexes)),
                sort_value=lambda place: len(place.line_indexes),
                alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            ),
        ]

    def _add_row_actions(self, row_menu: QMenu, place: ScriptPlace) -> None:
        """Right-click a place ▸ Re-use the plugins of ▸ …"""
        self.add_reuse_actions(
            row_menu, build_place_target(place.key), lambda: self.places_table.choose_row_by_key(place.key)
        )
