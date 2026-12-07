"""Edit and Mix ▸ Mapping's table: each track, folder or container of a Reaper project that has effects, mapped to a
character, one of its setups or a place of the script, whose plugins it gives.

One row per track or folder with plugins, and per container under it (`core/episode/montage/reaper_fx_reading.py`;
a track without effects is not listed): its name (indented as in Reaper), its plugins (with their preset), what it maps
to, and what that row has in the episode now. The mapping proposed by the name is in italics; a click on the cell (or
the right-click menu) changes it, "(not imported)" leaves the row out. When two rows map to the same character, setup
or place, the first one is used (a note says so). `get_chains()` gives the plugins of each mapped row, presets and
settings included.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.core.episode.montage.plugin_chains import ChainTarget, build_place_target
from easy_saga.core.episode.montage.reaper_fx_reading import TrackPlugins
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn

_INDENT = "    "  # a track inside a folder, a container inside its track, as Reaper shows them

RowKey = tuple[int, str]  # (track index, container name: "" for the track's own plugins)


@dataclass(frozen=True)
class _MappingRow:
    track: TrackPlugins
    target: ChainTarget | None
    is_chosen: bool = False  # the user chose the mapping (else proposed by the name)


class PluginMappingTable(QWidget):
    """The rows with plugins, each mapped to a character, setup or place (proposed, changeable)."""

    def __init__(self, describe_current: Callable[[ChainTarget], str], parent: QWidget | None = None) -> None:
        """`describe_current`: what a character's, setup's or place's row has in the episode now."""
        super().__init__(parent)
        self._describe_current = describe_current
        self._characters: tuple[ProjectCharacter, ...] = ()
        self._places: tuple[ScriptPlace, ...] = ()
        self._rows: dict[RowKey, _MappingRow] = {}
        self.tracks_table = DataTable(self._build_columns(), row_key=lambda row: row.track.row_key, is_sortable=False)
        self.duplicates_label = build_hint_label()
        table_layout = QVBoxLayout(self)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.tracks_table, stretch=1)
        table_layout.addWidget(self.duplicates_label)
        self._show_duplicates()
        self._name_table()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self._name_table()
        self._show_rows()

    def _name_table(self) -> None:
        self.tracks_table.setAccessibleName(self.tr("Tracks and what they are mapped to"))

    def show_tracks(
        self, tracks: Sequence[TrackPlugins], characters: Sequence[ProjectCharacter], places: Sequence[ScriptPlace]
    ) -> None:
        """The project's rows with plugins, each with its proposed mapping (the user's choices are forgotten)."""
        self._characters, self._places = tuple(characters), tuple(places)
        self._rows = {track.row_key: _MappingRow(track, track.proposed_match) for track in tracks}
        self._show_rows()

    def get_chains(self) -> dict[ChainTarget, tuple[ReaperPlugin, ...]]:
        """The plugins of each mapped row (target → plugins); the first row wins a target."""
        chains: dict[ChainTarget, tuple[ReaperPlugin, ...]] = {}
        for row in self._rows.values():
            if row.target is not None:
                chains.setdefault(row.target, row.track.plugins)
        return chains

    def choose_target(self, row_key: RowKey, target: ChainTarget | None) -> None:
        """Map a row to a character, setup or place (None: not imported)."""
        row = replace(self._rows[row_key], target=target, is_chosen=True)
        self._rows[row_key] = row
        self.tracks_table.replace_row(row)
        self._show_duplicates()

    def describe_target(self, target: ChainTarget | None) -> str:
        """ "Obiwan", "Obiwan ▸ Phone", "Taverne (place)", "(not imported)"."""
        if target is None:
            return self.tr("(not imported)")
        if target.is_place:
            place = next((place for place in self._places if place.key == target.place_key), None)
            return self.tr("{0} (place)").format(place.name if place is not None else target.place_key)
        character = next(
            (character for character in self._characters if character.character_id == target.character_id), None
        )
        if character is None:
            return target.character_id
        setup = next((setup for setup in character.recording_setups if setup.setup_id == target.setup_id), None)
        return f"{character.name} ▸ {setup.name}" if setup is not None else character.name

    def _show_rows(self) -> None:
        self.tracks_table.set_rows(list(self._rows.values()))
        self._show_duplicates()

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(
                title=lambda: self.tr("Track"),
                text=lambda row: _INDENT * row.track.depth + row.track.name,
                tooltip=self._describe_kind,
            ),
            TableColumn(title=lambda: self.tr("Plugins"), text=self._describe_plugins),
            TableColumn(
                title=lambda: self.tr("Maps to"),
                text=lambda row: self.describe_target(row.target),
                is_italic=lambda row: not row.is_chosen,
                choices=ColumnChoices(
                    title=lambda: self.tr("Maps to"),
                    list_choices=self._list_target_choices,
                    choose=lambda row, target: self.choose_target(row.track.row_key, target),
                ),
            ),
            TableColumn(
                title=lambda: self.tr("Now in the episode"),
                text=lambda row: self._describe_current(row.target) if row.target is not None else "",
            ),
        ]

    def _describe_kind(self, row: _MappingRow) -> str:
        if row.track.container_name:
            return self.tr("Container")
        return self.tr("Folder") if row.track.is_folder else self.tr("Track")

    def _describe_plugins(self, row: _MappingRow) -> str:
        names = [
            f"{plugin.name} ({plugin.preset_name})" if plugin.preset_name else plugin.name
            for plugin in row.track.plugins
        ]
        if row.track.skipped_count:
            names.append(self.tr("{0} of another kind, not imported").format(row.track.skipped_count))
        return ", ".join(names)

    def _list_target_choices(self, row: _MappingRow) -> list[Choice]:
        """(not imported), each character and, under it, its setups, then each place."""
        targets: list[ChainTarget | None] = [None]
        for character in self._characters:
            for setup_id in ("", *(setup.setup_id for setup in character.recording_setups)):
                targets.append(ChainTarget(character.character_id, setup_id))
        targets.extend(build_place_target(place.key) for place in self._places)
        return [Choice(self.describe_target(target), target, is_current=target == row.target) for target in targets]

    def _show_duplicates(self) -> None:
        """Two rows mapped to one target: the first one in the project's order is imported."""
        rows_by_target: dict[ChainTarget, list[_MappingRow]] = {}
        for row in self._rows.values():
            if row.target is not None:
                rows_by_target.setdefault(row.target, []).append(row)
        duplicates = [
            self.tr("{0}: {1} is used, not {2}").format(
                self.describe_target(target), rows[0].track.name, ", ".join(row.track.name for row in rows[1:])
            )
            for target, rows in rows_by_target.items()
            if len(rows) > 1
        ]
        self.duplicates_label.setText("\n".join(duplicates))
        self.duplicates_label.setVisible(bool(duplicates))
