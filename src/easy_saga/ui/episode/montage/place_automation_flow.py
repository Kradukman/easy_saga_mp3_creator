"""Edit and Mix ▸ Ongoing's places: Move the places' automation, and Add places, each with the user's answers.

Both back up the Reaper project first and write it over the original or as a new one (`change_reaper_project`).
- Move: each place's containers switch where its dialogs are now (`core/episode/montage/place_automation.py`).
- Add places (`core/episode/montage/place_adding.py`), asked in turn (any Cancel writes nothing):
  1. which of the project's tracks outside the Characters folder are a place's (`PlaceMappingDialog`, proposed by
     their names in italics; not asked when every track is a voice);
  2. with such tracks, what they become (`ask_place_tracks_choice`): a bypass per effect, the user's own sends, or one
     track with every place in a container;
  3. how the voices reach new place tracks, when never chosen (`ask_places_choices`, as Before); they are folder
     tracks when Before's layout is a folder one (`PlacesLayout.is_folder`);
  4. for a bypass per effect, when an effect is already automated, what the places do there
     (`ask_existing_automation`, each answer explained): every place after the user's last point, theirs kept and the
     others by the script, theirs alone in its window, or theirs overwritten;
  5. for one track, the old place tracks to remove (Tidy's dialog, none checked at first).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox, QVBoxLayout, QWidget

from easy_saga.audio.time_code import format_time_code
from easy_saga.core.episode.montage.montage_model import (
    MontageNames,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
)
from easy_saga.core.episode.montage.place_adding import (
    PlaceAdding,
    PlaceAddingRequest,
    PlaceTracksChoice,
    UserAutomationChoice,
    add_places,
    find_last_user_point,
    list_place_track_candidates,
    propose_place_tracks,
)
from easy_saga.core.episode.montage.place_automation import AutomationMove, PlaceScript, move_place_automation
from easy_saga.core.episode.montage.reaper_project_tidying import AskedTrack, find_characters_folder
from easy_saga.core.episode.montage.script_places import PlaceLines, ScriptPlace
from easy_saga.core.reaper.reaper_project_reading import ReaperProject
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.montage_places_choices import ask_places_choices
from easy_saga.ui.common.montage_settings import (
    read_one_track_routing,
    read_place_track_routing,
    read_places_layout,
)
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.episode.montage.explained_choice_dialog import ExplainedChoice, ask_explained_choice
from easy_saga.ui.episode.montage.montage_names import build_montage_names
from easy_saga.ui.episode.montage.montage_tab import MontageInputs, find_chosen_preset
from easy_saga.ui.episode.montage.reaper_tidying_flow import ProjectChange, ask_kept_tracks, change_reaper_project

# Whether Reaper reads a bypass written without its parameter number (`<PARMENV :bypass …>`): a plain effect without
# automation gets one only then (its number of parameters is unknown to the app). Checked in Reaper 7 on 2026-12-06
# with ReaEQ, AULowpass and a JS effect: each shows its Bypass lane and switches.
IS_BARE_BYPASS_READ_BY_REAPER = True
_INDENT = "    "  # a track inside a folder, as Reaper shows it


@dataclass(frozen=True)
class PlacesWritten:
    """A project written by Move or Add places: where, its backup, and what was done (for the status)."""

    written_path: Path
    backup_path: Path
    description: str


def list_script_places(inputs: MontageInputs) -> tuple[ScriptPlace, ...]:
    """The episode's places (their tracks and containers are found by their names)."""
    return tuple(ScriptPlace(place.key, place.name, ()) for place in inputs.places)


def move_places_automation(parent: QWidget, change: ProjectChange, inputs: MontageInputs) -> PlacesWritten | None:
    """Back up, move the places' automation to where the dialogs' clips are now, and write the project."""
    moves: list[AutomationMove] = []

    def move(project: ReaperProject) -> ReaperProject:
        moves.append(move_place_automation(project, _build_place_script(inputs), change.reaper_project_path.parent))
        return moves[0].project

    written = change_reaper_project(parent, change, move)
    if written is None:
        return None
    description = QCoreApplication.translate("PlaceAutomationFlow", "Places' automation moved: {0}.").format(
        ", ".join(moves[0].moved_place_names)
    )
    if moves[0].missing_place_names:
        description += " " + QCoreApplication.translate("PlaceAutomationFlow", "No container for: {0}.").format(
            ", ".join(moves[0].missing_place_names)
        )
    return PlacesWritten(*written, _describe_written(description, *written))


def add_places_to_project(parent: QWidget, change: ProjectChange, inputs: MontageInputs) -> PlacesWritten | None:
    """Back up, ask the user's choices, add the script's places to the project and write it."""
    names = build_montage_names()
    missing_presets: list[str] = []
    addings: list[PlaceAdding] = []

    def add(project: ReaperProject) -> ReaperProject | None:
        request = _ask_place_adding(parent, project, inputs, names, change.failure_title)
        if request is None:
            return None
        addings.append(
            add_places(
                project,
                _build_place_script(inputs),
                request,
                names,
                lambda plugin: find_chosen_preset(plugin, missing_presets),
                change.reaper_project_path.parent,
            )
        )
        return addings[0].project

    written = change_reaper_project(parent, change, add)
    if written is None:
        return None
    return PlacesWritten(*written, _describe_written(_describe_adding(addings[0], missing_presets), *written))


def ask_place_tracks_choice(parent: QWidget) -> PlaceTracksChoice | None:
    """What the user's place tracks become; None: cancelled."""
    question_box = QMessageBox(
        QMessageBox.Icon.Question,
        QCoreApplication.translate("PlaceAutomationFlow", "Add places"),
        QCoreApplication.translate(
            "PlaceAutomationFlow",
            "Some tracks are places. Keep several tracks without containers (each effect's bypass automated, or you "
            "automate their sends), or put every place in a container on one track (their effects moved into it)?",
        ),
        QMessageBox.StandardButton.Cancel,
        parent,
    )
    texts = {
        PlaceTracksChoice.BYPASS_PER_EFFECT: QCoreApplication.translate(
            "PlaceAutomationFlow", "Several tracks, a bypass per effect"
        ),
        PlaceTracksChoice.SENDS_BY_USER: QCoreApplication.translate(
            "PlaceAutomationFlow", "Several tracks, I automate the sends"
        ),
        PlaceTracksChoice.ONE_TRACK: QCoreApplication.translate(
            "PlaceAutomationFlow", "One track, a container per place"
        ),
    }
    buttons = {
        question_box.addButton(text, QMessageBox.ButtonRole.AcceptRole): choice for choice, text in texts.items()
    }
    question_box.exec()
    return buttons.get(question_box.clickedButton())


def ask_existing_automation(parent: QWidget, last_seconds: float) -> UserAutomationChoice | None:
    """What the places do where the user already automated some effects' bypass (`last_seconds`: their last point);
    None: cancelled."""
    choices = [
        ExplainedChoice(
            UserAutomationChoice.AFTER_LAST,
            QCoreApplication.translate("PlaceAutomationFlow", "After my last automation (at {0})").format(
                format_time_code(last_seconds)
            ),
            QCoreApplication.translate(
                "PlaceAutomationFlow",
                "Your places are done up to there: before it, only your automation plays and every other place is "
                "bypassed. After it, every place switches by the script.",
            ),
        ),
        ExplainedChoice(
            UserAutomationChoice.KEEP_MINE,
            QCoreApplication.translate("PlaceAutomationFlow", "Keep mine, automate the other places"),
            QCoreApplication.translate(
                "PlaceAutomationFlow",
                "You worked on one ambiance for a scene: your automation stays as it is, every other place switches "
                "by the script over the whole episode.",
            ),
        ),
        ExplainedChoice(
            UserAutomationChoice.MINE_REPLACES,
            QCoreApplication.translate("PlaceAutomationFlow", "Mine replaces the script where it is"),
            QCoreApplication.translate(
                "PlaceAutomationFlow",
                "You moved a dialog to another place: from your first point to your last, only your automation plays "
                "and every other place is bypassed. Before and after, the script decides.",
            ),
        ),
        ExplainedChoice(
            UserAutomationChoice.OVERWRITE,
            QCoreApplication.translate("PlaceAutomationFlow", "Overwrite mine"),
            QCoreApplication.translate("PlaceAutomationFlow", "Your automation is replaced by the script's."),
        ),
    ]
    return ask_explained_choice(
        parent,
        QCoreApplication.translate("PlaceAutomationFlow", "Add places"),
        QCoreApplication.translate(
            "PlaceAutomationFlow",
            "Your place tracks already have automation. What should the places do?",
        ),
        choices,
    )


@dataclass(frozen=True)
class _MappingRow:
    track_index: int
    name: str
    depth: int
    place_key: str  # "" when not a place
    is_chosen: bool = False  # the user chose it (else proposed by the name)


class PlaceMappingDialog(QDialog):
    """The project's tracks outside the Characters folder, each mapped to a place or to none (proposed by its name in
    italics; a click on the cell or a right-click changes it)."""

    def __init__(
        self,
        parent: QWidget | None,
        project: ReaperProject,
        places: Sequence[ScriptPlace],
        proposed: dict[int, str],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Add places"))
        self._places = tuple(places)
        depths = _list_depths(project)
        self._rows = {
            index: _MappingRow(index, project.tracks[index].name, depths[index], proposed.get(index, ""))
            for index in list_place_track_candidates(project)
        }
        explanation_label = build_hint_label()
        explanation_label.setText(self.tr("Which of these tracks are a place's? The others are left as they are."))
        self.tracks_table = DataTable(self._build_columns(), row_key=lambda row: row.track_index, is_sortable=False)
        self.tracks_table.set_rows(list(self._rows.values()))
        dialog_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dialog_buttons.accepted.connect(self.accept)
        dialog_buttons.rejected.connect(self.reject)
        style_state.set_primary_buttons(dialog_buttons)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(explanation_label)
        dialog_layout.addWidget(self.tracks_table, stretch=1)
        dialog_layout.addWidget(dialog_buttons)

    def get_track_places(self) -> dict[int, str]:
        """The place of each track mapped to one, by track index."""
        return {index: row.place_key for index, row in self._rows.items() if row.place_key}

    def choose_place(self, track_index: int, place_key: str) -> None:
        """Map a track to a place ("": to none)."""
        self._rows[track_index] = replace(self._rows[track_index], place_key=place_key, is_chosen=True)
        self.tracks_table.replace_row(self._rows[track_index])

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(title=lambda: self.tr("Track"), text=lambda row: _INDENT * row.depth + row.name),
            TableColumn(
                title=lambda: self.tr("Place"),
                text=lambda row: self._describe_place(row.place_key),
                is_italic=lambda row: not row.is_chosen,
                choices=ColumnChoices(
                    title=lambda: self.tr("Place"),
                    list_choices=self._list_place_choices,
                    choose=lambda row, place_key: self.choose_place(row.track_index, place_key),
                ),
            ),
        ]

    def _describe_place(self, place_key: str) -> str:
        place = next((place for place in self._places if place.key == place_key), None)
        return place.name if place is not None else self.tr("(not a place)")

    def _list_place_choices(self, row: _MappingRow) -> list[Choice]:
        place_keys = ["", *(place.key for place in self._places)]
        return [Choice(self._describe_place(key), key, is_current=key == row.place_key) for key in place_keys]


def _ask_place_adding(
    parent: QWidget, project: ReaperProject, inputs: MontageInputs, names: MontageNames, failure_title: str
) -> PlaceAddingRequest | None:
    """The user's answers (see the module's docstring); None when cancelled or nothing can be added."""
    if find_characters_folder(project) is None:
        QMessageBox.warning(
            parent,
            failure_title,
            QCoreApplication.translate(
                "PlaceAutomationFlow", "The project has no Characters folder: the places would hear no voice."
            ),
        )
        return None
    track_places = _ask_track_places(parent, project, list_script_places(inputs), names)
    if track_places is None:
        return None
    choice = ask_place_tracks_choice(parent) if track_places else PlaceTracksChoice.ONE_TRACK
    if choice is None:
        return None
    is_one_track = choice == PlaceTracksChoice.ONE_TRACK
    has_missing_places = any(place.key not in track_places.values() for place in inputs.places)
    is_folder = (read_places_layout() or PlacesLayout.TRACK_PER_PLACE).is_folder
    layout = PlacesLayout.build(is_one_track, is_folder)
    if (is_one_track or has_missing_places) and not ask_places_choices(parent, layout):
        return None
    mode: UserAutomationChoice | None = UserAutomationChoice.OVERWRITE
    last_seconds = find_last_user_point(project, list(track_places))
    if choice == PlaceTracksChoice.BYPASS_PER_EFFECT and last_seconds is not None:
        mode = ask_existing_automation(parent, last_seconds)
    removed_indexes = _ask_removed_tracks(parent, project, track_places) if is_one_track else frozenset()
    if mode is None or removed_indexes is None:
        return None
    return PlaceAddingRequest(
        inputs.places,
        track_places,
        choice,
        read_one_track_routing() or OneTrackRouting.AROUND_CHARACTERS,
        read_place_track_routing() or PlaceTrackRouting.SEND_AND_VOLUME,
        mode,
        removed_indexes,
        IS_BARE_BYPASS_READ_BY_REAPER,
        is_folder,
    )


def _ask_track_places(
    parent: QWidget, project: ReaperProject, places: Sequence[ScriptPlace], names: MontageNames
) -> dict[int, str] | None:
    """The user's place tracks (none asked when every track is a voice); None: cancelled."""
    if not list_place_track_candidates(project):
        return {}
    mapping_dialog = PlaceMappingDialog(parent, project, places, propose_place_tracks(project, places, names))
    if not mapping_dialog.exec():
        return None
    return mapping_dialog.get_track_places()


def _ask_removed_tracks(parent: QWidget, project: ReaperProject, track_places: dict[int, str]) -> frozenset[int] | None:
    """The old place tracks the user removes once their effects are in the containers; None: cancelled."""
    if not track_places:
        return frozenset()
    asked_tracks = tuple(
        AskedTrack(index, project.tracks[index].name, project.tracks[index].depth_change > 0)
        for index in sorted(track_places)
    )
    explanation = QCoreApplication.translate(
        "PlaceAutomationFlow",
        "Their effects are now in the places' containers. Check the tracks to remove; the others stay as they are.",
    )
    kept_indexes = ask_kept_tracks(parent, asked_tracks, explanation)
    return None if kept_indexes is None else frozenset(track_places) - kept_indexes


def _build_place_script(inputs: MontageInputs) -> PlaceScript:
    return PlaceScript(
        list_script_places(inputs), inputs.place_lines or PlaceLines({}), inputs.dialog_lines, inputs.transcripts
    )


def _describe_adding(adding: PlaceAdding, missing_presets: Sequence[str]) -> str:
    descriptions = []
    if adding.added_place_names:
        descriptions.append(
            QCoreApplication.translate("PlaceAutomationFlow", "Places added: {0}.").format(
                ", ".join(adding.added_place_names)
            )
        )
    if adding.automated_place_names:
        descriptions.append(
            QCoreApplication.translate("PlaceAutomationFlow", "Effects switched by place: {0}.").format(
                ", ".join(adding.automated_place_names)
            )
        )
    if adding.unautomated_effects:
        descriptions.append(
            QCoreApplication.translate(
                "PlaceAutomationFlow", "Not automated (no effect, or its bypass is not known): {0}."
            ).format(", ".join(adding.unautomated_effects))
        )
    if missing_presets:
        descriptions.append(
            QCoreApplication.translate(
                "PlaceAutomationFlow", "Presets not found in Reaper's folder (default settings used): {0}"
            ).format(", ".join(dict.fromkeys(missing_presets)))
        )
    return "\n".join(descriptions) or QCoreApplication.translate("PlaceAutomationFlow", "Nothing to add.")


def _describe_written(description: str, written_path: Path, backup_path: Path) -> str:
    return QCoreApplication.translate("PlaceAutomationFlow", "{0}\nWritten: {1}\nBackup: {2}").format(
        description, written_path, backup_path
    )


def _list_depths(project: ReaperProject) -> list[int]:
    """Each track's folder depth (0 at the top)."""
    depths = []
    depth = 0
    for track in project.tracks:
        depths.append(depth)
        depth += track.depth_change
    return depths
