"""Edit and Mix ▸ Ongoing ▸ Import plugins…: link each track of a Reaper project that has plugins to a character (or
one of its setups), then import their plugins into the episode (Edit and Mix ▸ Characters).

One row per track or folder with plugins (`core/episode/montage/reaper_fx_reading.py`): its name (indented as in
Reaper), its plugins (with their preset), the character or setup it goes to, and what that row has in the episode now.
The link proposed by the track's name is in italics; a click on the cell (or the right-click menu) changes it, "(not
imported)" leaves the track out. When two tracks go to the same row, the first one is used (a note says so). Import
gives `get_chains()`: the plugins of each linked row, presets and settings included, which replace the episode's.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.core.episode.montage.reaper_fx_reading import TrackMatch, TrackPlugins, list_tracks_with_plugins
from easy_saga.core.reaper.reaper_project_reading import ReaperProject
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn
from easy_saga.ui.common.theme.spacing import apply_dialog_margins

_INDENT = "    "  # a track inside a folder, as Reaper shows it
_DIALOG_WIDTH = 900
_DIALOG_HEIGHT = 500


def ask_plugins_to_import(
    parent: QWidget,
    project_name: str,
    project: ReaperProject,
    characters: Sequence[ProjectCharacter],
    describe_current: Callable[[TrackMatch], str],
) -> dict[tuple[str, str], tuple[ReaperPlugin, ...]]:
    """The chains the user imports from the project's tracks with plugins (none when cancelled)."""
    tracks = list_tracks_with_plugins(project, characters)
    dialog = PluginImportDialog(parent, project_name, tracks, characters, describe_current)
    return dialog.get_chains() if dialog.exec() == QDialog.DialogCode.Accepted else {}


@dataclass(frozen=True)
class _ImportRow:
    track: TrackPlugins
    match: TrackMatch | None
    is_chosen: bool = False  # the user chose the link (else proposed by the track's name)


class PluginImportDialog(QDialog):
    """The tracks with plugins, each linked to a character or setup (proposed, changeable); Import or Cancel."""

    def __init__(
        self,
        parent: QWidget | None,
        project_name: str,
        tracks: Sequence[TrackPlugins],
        characters: Sequence[ProjectCharacter],
        describe_current: Callable[[TrackMatch], str],
    ) -> None:
        """`describe_current`: what a row (character or setup) has in the episode now."""
        super().__init__(parent)
        self._characters = tuple(characters)
        self._describe_current = describe_current
        self._rows = {track.track_index: _ImportRow(track, track.proposed_match) for track in tracks}
        self.setWindowTitle(self.tr("Import the plugins of {0}").format(project_name))
        self.hint_label = build_hint_label()
        self.hint_label.setText(
            self.tr(
                "The plugins of each linked track replace the episode's plugins of that character or setup, with their "
                "presets and settings (Edit and Mix ▸ Characters). Click a Character cell to change the link."
            )
        )
        self.duplicates_label = build_hint_label()
        self.tracks_table = DataTable(
            self._build_columns(), row_key=lambda row: row.track.track_index, is_sortable=False
        )
        self.tracks_table.set_rows(list(self._rows.values()))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button = buttons.addButton(self.tr("Import"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.hint_label)
        dialog_layout.addWidget(self.tracks_table, stretch=1)
        dialog_layout.addWidget(self.duplicates_label)
        dialog_layout.addWidget(buttons)
        self.resize(_DIALOG_WIDTH, _DIALOG_HEIGHT)
        self._show_duplicates()

    def get_chains(self) -> dict[tuple[str, str], tuple[ReaperPlugin, ...]]:
        """The plugins of each linked row ((character id, setup id) → plugins); the first track wins a row."""
        chains: dict[tuple[str, str], tuple[ReaperPlugin, ...]] = {}
        for row in self._rows.values():
            if row.match is not None:
                chains.setdefault((row.match.character_id, row.match.setup_id), row.track.plugins)
        return chains

    def choose_match(self, track_index: int, match: TrackMatch | None) -> None:
        """Link a track to a row (None: not imported)."""
        row = replace(self._rows[track_index], match=match, is_chosen=True)
        self._rows[track_index] = row
        self.tracks_table.replace_row(row)
        self._show_duplicates()

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(
                title=lambda: self.tr("Track"),
                text=lambda row: _INDENT * row.track.depth + row.track.name,
                tooltip=lambda row: self.tr("Folder") if row.track.is_folder else self.tr("Track"),
            ),
            TableColumn(title=lambda: self.tr("Plugins"), text=self._describe_plugins),
            TableColumn(
                title=lambda: self.tr("Character"),
                text=lambda row: self._describe_match(row.match),
                is_italic=lambda row: not row.is_chosen,
                choices=ColumnChoices(
                    title=lambda: self.tr("Character"),
                    list_choices=self._list_match_choices,
                    choose=lambda row, match: self.choose_match(row.track.track_index, match),
                ),
            ),
            TableColumn(
                title=lambda: self.tr("Now in the episode"),
                text=lambda row: self._describe_current(row.match) if row.match is not None else "",
            ),
        ]

    def _describe_plugins(self, row: _ImportRow) -> str:
        names = [
            f"{plugin.name} ({plugin.preset_name})" if plugin.preset_name else plugin.name
            for plugin in row.track.plugins
        ]
        if row.track.skipped_count:
            names.append(self.tr("{0} of another kind, not imported").format(row.track.skipped_count))
        return ", ".join(names)

    def _describe_match(self, match: TrackMatch | None) -> str:
        if match is None:
            return self.tr("(not imported)")
        character = next(character for character in self._characters if character.character_id == match.character_id)
        setup = next((setup for setup in character.recording_setups if setup.setup_id == match.setup_id), None)
        return f"{character.name} ▸ {setup.name}" if setup is not None else character.name

    def _list_match_choices(self, row: _ImportRow) -> list[Choice]:
        """(not imported), then each character and, under it, its setups."""
        choices = [Choice(self.tr("(not imported)"), None, is_current=row.match is None)]
        for character in self._characters:
            for setup_id in ("", *(setup.setup_id for setup in character.recording_setups)):
                match = TrackMatch(character.character_id, setup_id)
                choices.append(Choice(self._describe_match(match), match, is_current=match == row.match))
        return choices

    def _show_duplicates(self) -> None:
        """Two tracks linked to one row: the first one in the project's order is imported."""
        linked = [row for row in self._rows.values() if row.match is not None]
        rows_by_match: dict[TrackMatch, list[_ImportRow]] = {}
        for row in linked:
            rows_by_match.setdefault(row.match, []).append(row)
        duplicates = [
            self.tr("{0}: {1} is used, not {2}").format(
                self._describe_match(match), rows[0].track.name, ", ".join(row.track.name for row in rows[1:])
            )
            for match, rows in rows_by_match.items()
            if len(rows) > 1
        ]
        self.duplicates_label.setText("\n".join(duplicates))
        self.duplicates_label.setVisible(bool(duplicates))
        self.import_button.setEnabled(bool(linked))
