"""The Montage feature's Ongoing tab: tidy the Reaper project of an episode being edited.

The user drops a Reaper project (`.rpp`) on the tab, or chooses it. Each character's clips are then gathered on the
fewest tracks and the empty tracks and folders removed (`core/episode/montage/reaper_project_tidying.py`); the
Sound design, Music and Ambiance folders too when checked. The project's tracks are listed with their kind: found
(a character's folder by its name or its place in the Characters folder, the others by their name), or chosen by the
user (several rows at once: Shift or Cmd click, then a click on the Kind cell or a right-click). The characters
found are named above the list. A backup goes into the Easy Saga project first, so the project must be saved; the
result is written over the original or as a new project beside it (the same choice as Settings ▸ General ▸ Edit and
Mix). After a tidying with kinds chosen by hand, the user is asked whether the project should remember them
(`track_kinds_saved`).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QShowEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from easy_saga.core.episode.montage.reaper_fx_reading import TrackMatch, has_plugins
from easy_saga.core.episode.montage.reaper_backups import ProjectBackup, list_project_backups
from easy_saga.core.episode.montage.reaper_project import REAPER_PROJECT_EXTENSION
from easy_saga.core.reaper.reaper_project_reading import ReaperProject, read_reaper_project
from easy_saga.core.episode.montage.reaper_project_tidying import (
    FoundBy,
    ProjectTrack,
    TidyingChoices,
    TrackKind,
    get_track_kind_key,
    list_project_tracks,
)
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.file_drop import FileDrop, list_local_dropped_paths
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.montage_settings import (
    read_is_kind_tidied,
    read_is_new_project_created_when_tidying,
    save_is_kind_tidied,
    save_is_new_project_created_when_tidying,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTree
from easy_saga.ui.common.tables.table_column import Choice, ColumnChoices, TableColumn
from easy_saga.ui.common.theme.spacing import SPACING_M, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.episode.montage.montage_names import build_montage_names
from easy_saga.ui.episode.montage.generated_projects_list import GeneratedProjectsList
from easy_saga.ui.episode.montage.plugin_import_dialog import ask_plugins_to_import
from easy_saga.ui.episode.montage.reaper_project_recovery import ask_reaper_project_path, restore_backup
from easy_saga.ui.episode.montage.montage_tab import MontageInputs
from easy_saga.ui.episode.montage.reaper_tidying_flow import TidyingOutcome, TidyingRequest, tidy_reaper_project

LAST_TIDIED_FOLDER_SETTING = "montage/last_tidied_folder"
_KINDS_TO_TIDY = (TrackKind.SOUND_DESIGN, TrackKind.MUSIC, TrackKind.AMBIANCE)


@dataclass
class _TrackRow:
    """A row of the tracks' list: the track (with its kind), the tracks of its folder."""

    track: ProjectTrack
    children: list["_TrackRow"] = field(default_factory=list)


class OngoingMontageTab(DockableArea):
    """The Reaper project to tidy (dropped or chosen), what to tidy with the characters, the other tracks' kinds,
    the Tidy button and what it did."""

    track_kinds_saved = Signal(object)  # tuple[tuple[str, str], ...]: (kind key, kind value) to remember
    project_written = Signal(object)  # the Path of a new Reaper project Tidy wrote
    project_relocated = Signal(object, object)  # (old Path, new Path): a listed project found again or restored
    plugins_imported = Signal(object)  # {(character id, setup id): plugins}: the project's plugins for the episode

    def __init__(self, read_inputs: Callable[[], MontageInputs]) -> None:
        super().__init__("montage.ongoing", has_title_bar=False)
        self._read_inputs = read_inputs
        self._recording_setups = EpisodeRecordingSetups()
        self._project_folder: Path | None = None
        self._saved_kinds: dict[str, TrackKind] = {}
        self._reaper_project_path: Path | None = None
        self._reaper_project: ReaperProject | None = None
        self._tracks: tuple[ProjectTrack, ...] = ()
        self._chosen_kinds: dict[int, TrackKind] = {}  # by track index: the kinds the user chose
        self.title_label = QLabel()
        set_text_role(self.title_label, "title")
        self.explanation_label = build_hint_label()
        self.choose_button = QPushButton()
        self.choose_button.clicked.connect(self._on_choose_clicked)
        self.file_label = QLabel()
        self.file_label.setWordWrap(True)
        self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.drop = FileDrop(self, _get_dropped_reaper_projects)
        self.drop.files_dropped.connect(lambda paths: self.open_reaper_project(paths[0]))
        self.generated_projects = GeneratedProjectsList()
        self.generated_projects.project_chosen.connect(self.open_reaper_project)
        self.generated_projects.find_backups = self._find_backups
        self.generated_projects.reconnect_requested.connect(self._on_reconnect_requested)
        self.generated_projects.restore_requested.connect(self._on_restore_requested)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(self.title_label)
        tab_layout.addWidget(self.explanation_label)
        file_row = QHBoxLayout()
        file_row.addWidget(self.choose_button)
        file_row.addWidget(self.file_label, stretch=1)
        tab_layout.addLayout(file_row)
        tab_layout.addWidget(self.generated_projects)
        tab_layout.addLayout(self._build_choices())
        tab_layout.addWidget(self.tracks_label)
        tab_layout.addWidget(self.characters_label)
        tab_layout.addWidget(self.kinds_hint_label)
        tab_layout.addWidget(self.tracks_table, stretch=1)
        tab_layout.addSpacing(SPACING_M)
        actions_row = QHBoxLayout()
        actions_row.addWidget(self.tidy_button)
        actions_row.addWidget(self.import_plugins_button)
        actions_row.addStretch(1)
        tab_layout.addLayout(actions_row)
        tab_layout.addWidget(self.status_label)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- What the tab is given -----------------------------------------------------------

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The project's characters: their folders are tidied."""
        self._recording_setups = recording_setups
        if self._reaper_project is not None:
            self._show_tracks()

    def set_project_folder(self, project_folder: Path | None) -> None:
        """Where the backups go; None: the project is not saved yet (nothing can be tidied)."""
        self._project_folder = project_folder
        self._update_tidy_button()

    def set_saved_track_kinds(self, track_kinds: tuple[tuple[str, str], ...]) -> None:
        """The kinds the project remembers (by track name); the list shows them."""
        self._saved_kinds = {
            kind_key: TrackKind(kind_value)
            for kind_key, kind_value in track_kinds
            if kind_value in {kind.value for kind in TrackKind}
        }
        if self._reaper_project is not None:
            self._show_tracks()

    # ----- The project to tidy -------------------------------------------------------------

    def set_generated_projects(self, project_paths: tuple[str, ...]) -> None:
        """The Reaper projects the app wrote for the episode, the latest first: a double-click opens one."""
        self.generated_projects.set_project_paths(project_paths)

    def open_reaper_project(self, reaper_project_path: Path) -> None:
        """Read the project and list its tracks with their kinds (nothing is changed yet)."""
        try:
            reaper_project = read_reaper_project(reaper_project_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as error:
            QMessageBox.warning(
                self,
                self.tr("Cannot open the Reaper project"),
                self.tr("{0} could not be read:\n{1}").format(reaper_project_path.name, error),
            )
            return
        QSettings().setValue(LAST_TIDIED_FOLDER_SETTING, str(reaper_project_path.parent))
        self._reaper_project_path = reaper_project_path
        self._reaper_project = reaper_project
        self._chosen_kinds = {}
        self.file_label.setText(str(reaper_project_path))
        self.status_label.clear()
        self._show_tracks()
        self._update_tidy_button()

    def tidy(self) -> TidyingOutcome | None:
        """Back up, tidy and write the project (the user's answers asked on the way); None when nothing was written."""
        if self._reaper_project_path is None or self._project_folder is None:
            return None
        inputs = self._read_inputs()
        request = TidyingRequest(
            self._reaper_project_path,
            self._project_folder,
            inputs.episode_id,
            self._build_choices_for(inputs),
            self.new_project_radio.isChecked(),
        )
        outcome = tidy_reaper_project(self, request)
        if outcome is None:
            return None
        self._offer_to_save_kinds()
        if outcome.written_path != request.reaper_project_path:  # a new project: listed with the generated ones
            self.project_written.emit(outcome.written_path)
        self.open_reaper_project(outcome.written_path)
        self.status_label.setText(self._describe_outcome(outcome))
        return outcome

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Edit and Mix ▸ Ongoing"))
        self.explanation_label.setText(
            self.tr(
                "Drop here the Reaper project of the episode being edited (or choose it, or double-click or drag one "
                "the app wrote below). Tidy gathers each "
                'character\'s clips on the fewest tracks ("Joe 1", "Joe 2"…, all heard; a folder per setup stays) '
                "and removes the empty tracks and folders. A character's folder is found by its name, or because it "
                "is in the Characters folder; choose Character for the others. Close the project in Reaper first."
            )
        )
        self.choose_button.setText(self.tr("Choose…"))
        if self._reaper_project_path is None:
            self.file_label.setText(self.tr("No Reaper project yet."))
        self.also_tidy_label.setText(self.tr("Also tidy:"))
        for kind, check_box in self.kind_check_boxes.items():
            check_box.setText(self._get_kind_name(kind))
        self.edit_original_radio.setText(self.tr("Edit the original project"))
        self.new_project_radio.setText(self.tr("Create a new project"))
        self.tracks_label.setText(self.tr("Tracks of the Reaper project"))
        self.tidy_button.setText(self.tr("Tidy the Reaper project"))
        self.import_plugins_button.setText(self.tr("Import plugins…"))
        self.import_plugins_button.setToolTip(
            self.tr("Give the characters of this episode the plugins of their tracks, with their presets and settings")
        )
        if self._reaper_project is not None:
            self._show_tracks()
        self._update_tidy_button()

    # ----- Building ------------------------------------------------------------------------

    def _build_choices(self) -> QVBoxLayout:
        """The kinds tidied too, where the result goes, the other tracks' list, the Tidy button and its result."""
        self.also_tidy_label = QLabel()
        kinds_row = QHBoxLayout()
        kinds_row.setSpacing(SPACING_M)
        kinds_row.addWidget(self.also_tidy_label)
        self.kind_check_boxes = {kind: QCheckBox() for kind in _KINDS_TO_TIDY}
        for kind, check_box in self.kind_check_boxes.items():
            check_box.setChecked(read_is_kind_tidied(kind))
            check_box.toggled.connect(lambda is_checked, kind=kind: self._on_kind_toggled(kind, is_checked))
            kinds_row.addWidget(check_box)
        kinds_row.addStretch(1)
        self.edit_original_radio, self.new_project_radio = QRadioButton(), QRadioButton()
        self.result_group = QButtonGroup(self)
        result_row = QHBoxLayout()
        result_row.setSpacing(SPACING_M)
        for radio in (self.edit_original_radio, self.new_project_radio):
            self.result_group.addButton(radio)
            result_row.addWidget(radio)
        result_row.addStretch(1)
        self._show_saved_result_choice()
        self.new_project_radio.toggled.connect(save_is_new_project_created_when_tidying)
        self.tracks_label = QLabel()
        set_text_role(self.tracks_label, "section")
        self.characters_label = build_hint_label()
        self.kinds_hint_label = build_hint_label()
        self.tracks_table = DataTree(
            self._build_columns(), lambda row: row.track.index, lambda row: row.children, is_multi_select=True
        )
        self.tidy_button = QPushButton()
        set_style_role(self.tidy_button, "primary")
        self.tidy_button.clicked.connect(self.tidy)
        self.import_plugins_button = QPushButton()
        self.import_plugins_button.clicked.connect(self.import_plugins)
        self.describe_current_plugins: Callable[[TrackMatch], str] = lambda _match: ""  # given by the section
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        choices_layout = QVBoxLayout()
        choices_layout.addLayout(kinds_row)
        choices_layout.addLayout(result_row)
        return choices_layout

    def _build_columns(self) -> list[TableColumn]:
        kind_choices = ColumnChoices(
            title=lambda: self.tr("Kind"),
            list_choices=self._list_kind_choices,
            choose_rows=self._on_kinds_chosen,
        )
        return [
            TableColumn(title=lambda: self.tr("Track"), text=lambda row: row.track.name),
            TableColumn(
                title=lambda: self.tr("Kind"),
                text=lambda row: self._get_kind_name(row.track.kind),
                is_italic=lambda row: row.track.found_by != FoundBy.CHOSEN,  # found, not chosen
                choices=kind_choices,
            ),
        ]

    # ----- Kinds ---------------------------------------------------------------------------

    def _show_tracks(self) -> None:
        if self._reaper_project is None:
            return
        self._tracks = list_project_tracks(self._reaper_project, self._build_choices_for(self._read_inputs()))
        self.tracks_table.set_rows(_build_track_rows(self._tracks))
        self._show_characters_found()
        self._show_missing_kinds()

    def _show_characters_found(self) -> None:
        character_names = [track.name for track in self._tracks if track.kind == TrackKind.CHARACTER]
        if character_names:
            self.characters_label.setText(
                self.tr("Characters found ({0}): {1}").format(len(character_names), ", ".join(character_names))
            )
        else:
            self.characters_label.setText(
                self.tr("No character folder found: select their folders below, then choose Character.")
            )

    def _build_choices_for(self, inputs: MontageInputs, is_chosen_kinds_used: bool = True) -> TidyingChoices:
        kinds_to_tidy = frozenset(kind for kind, check_box in self.kind_check_boxes.items() if check_box.isChecked())
        montage_names = build_montage_names()
        return TidyingChoices(
            characters=self._recording_setups.characters,
            speakers=tuple(dict.fromkeys(dialog_line.speaker for dialog_line in inputs.dialog_lines)),
            kinds_by_index=dict(self._chosen_kinds) if is_chosen_kinds_used else {},
            kinds_to_tidy=kinds_to_tidy,
            take_folder_names=(montage_names.good_take, montage_names.bad_take, montage_names.improvisation),
            saved_kinds=self._saved_kinds,
            characters_folder_names=(montage_names.characters,),
        )

    def _on_kinds_chosen(self, rows: list[_TrackRow], kind: TrackKind) -> None:
        """The kind given to the rows; Character only to the folders among them."""
        for row in rows:
            if kind != TrackKind.CHARACTER or row.track.is_folder:
                self._chosen_kinds[row.track.index] = kind
        self._show_tracks()

    def _on_kind_toggled(self, kind: TrackKind, is_checked: bool) -> None:
        save_is_kind_tidied(kind, is_checked)
        self._show_missing_kinds()

    def _show_missing_kinds(self) -> None:
        """Say which checked kind has no track: the user may choose it in the list."""
        kinds_found = {track.kind for track in self._tracks}
        missing_names = [
            self._get_kind_name(kind)
            for kind, check_box in self.kind_check_boxes.items()
            if check_box.isChecked() and kind not in kinds_found
        ]
        self.kinds_hint_label.setVisible(bool(missing_names) and self._reaper_project is not None)
        self.kinds_hint_label.setText(
            self.tr(
                "No track found for: {0}. Select its tracks below (Shift or Cmd click), then choose their kind."
            ).format(", ".join(missing_names))
        )

    def _offer_to_save_kinds(self) -> None:
        """Kinds chosen by hand that the project does not know yet: ask whether to remember them."""
        if self._reaper_project is None:
            return
        unchosen_tracks = list_project_tracks(self._reaper_project, self._build_choices_for(self._read_inputs(), False))
        new_kinds = {
            get_track_kind_key(track.name): self._chosen_kinds[track.index]
            for track in unchosen_tracks
            if track.index in self._chosen_kinds and self._chosen_kinds[track.index] != track.kind
        }
        if not new_kinds:
            return
        answer = QMessageBox.question(
            self,
            self.tr("Remember the kinds"),
            self.tr(
                "Remember the kinds you chose in the Easy Saga project? The tracks with these names will then be "
                "recognized in every episode."
            ),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.track_kinds_saved.emit(tuple((kind_key, kind.value) for kind_key, kind in new_kinds.items()))

    def _list_kind_choices(self, row: _TrackRow) -> list[Choice]:
        """Character for a folder only (a character's tracks are in a folder)."""
        kinds_in_menu = (*((TrackKind.CHARACTER,) if row.track.is_folder else ()), *_KINDS_TO_TIDY, TrackKind.NONE)
        return [Choice(self._get_kind_name(kind), kind, is_current=kind == row.track.kind) for kind in kinds_in_menu]

    def _get_kind_name(self, kind: TrackKind) -> str:
        kind_names = {
            TrackKind.CHARACTER: self.tr("Character"),
            TrackKind.SOUND_DESIGN: self.tr("Sound design"),
            TrackKind.MUSIC: self.tr("Music"),
            TrackKind.AMBIANCE: self.tr("Ambiance"),
            TrackKind.NONE: self.tr("None"),
        }
        return kind_names[kind]

    # ----- Other ---------------------------------------------------------------------------

    def _show_saved_result_choice(self) -> None:
        """Edit or create, as saved: it may have been changed in the settings."""
        is_new_project_created = read_is_new_project_created_when_tidying()
        (self.new_project_radio if is_new_project_created else self.edit_original_radio).setChecked(True)

    def import_plugins(self) -> None:
        """Import plugins…: the user links the tracks with plugins to characters; their plugins go to the episode."""
        if self._reaper_project is None:
            return
        project_name, characters = self._reaper_project_path.name, self._recording_setups.characters
        chains = ask_plugins_to_import(
            self, project_name, self._reaper_project, characters, self.describe_current_plugins
        )
        if chains:
            self.plugins_imported.emit(chains)
            self.status_label.setText(self.tr("Plugins imported for {0} characters or setups.").format(len(chains)))

    def _update_tidy_button(self) -> None:
        is_ready = self._reaper_project is not None and self._project_folder is not None
        self.tidy_button.setEnabled(is_ready)
        self.import_plugins_button.setEnabled(self._reaper_project is not None and has_plugins(self._reaper_project))
        if self._project_folder is None:
            self.tidy_button.setToolTip(self.tr("Save the Easy Saga project first: the backup goes in it."))
        else:
            self.tidy_button.setToolTip(self.tr("A backup of the Reaper project is kept in the Easy Saga project."))

    def _describe_outcome(self, outcome: TidyingOutcome) -> str:
        summary = outcome.summary
        return self.tr("{0} clips moved, {1} tracks and {2} folders removed.\nWritten: {3}\nBackup: {4}").format(
            summary.clips_moved,
            summary.tracks_removed,
            summary.folders_removed,
            outcome.written_path,
            outcome.backup_path,
        )

    def _on_choose_clicked(self) -> None:
        last_folder = QSettings().value(LAST_TIDIED_FOLDER_SETTING, "", str)
        chosen_path = ask_reaper_project_path(self, self.tr("Tidy a Reaper project"), last_folder)
        if chosen_path is not None:
            self.open_reaper_project(chosen_path)

    # ----- A listed project found again --------------------------------------------------------

    def _find_backups(self, project_path: Path) -> list[ProjectBackup]:
        """The copies the Easy Saga project keeps of a listed project (none while the project is not saved)."""
        if self._project_folder is None:
            return []
        return list_project_backups(self._project_folder, self._read_inputs().episode_id, project_path)

    def _on_reconnect_requested(self, project_path: Path) -> None:
        """Browse…: where the project is now (from its old folder, if it is still there)."""
        is_old_folder_there = project_path.parent.is_dir()
        start_folder = (
            str(project_path.parent) if is_old_folder_there else QSettings().value(LAST_TIDIED_FOLDER_SETTING, "", str)
        )
        chosen_path = ask_reaper_project_path(
            self, self.tr("Where is {0} now?").format(project_path.name), start_folder
        )
        if chosen_path is not None:
            self._relocate(project_path, chosen_path)

    def _on_restore_requested(self, project_path: Path, backup: ProjectBackup) -> None:
        if self._project_folder is None:
            return
        episode_id = self._read_inputs().episode_id
        restored_path = restore_backup(self, self._project_folder, episode_id, project_path, backup)
        if restored_path is not None:
            self._relocate(project_path, restored_path)

    def _relocate(self, old_path: Path, new_path: Path) -> None:
        """The list points to the project's new place, and the project is opened there."""
        self.project_relocated.emit(old_path, new_path)
        self.open_reaper_project(new_path)

    def showEvent(self, event: QShowEvent) -> None:
        """The result choice as saved: it may have been changed in the settings meanwhile."""
        super().showEvent(event)
        self.new_project_radio.blockSignals(True)
        self._show_saved_result_choice()
        self.new_project_radio.blockSignals(False)


def _get_dropped_reaper_projects(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """One Reaper project file dragged (several: refused)."""
    dropped_paths = list_local_dropped_paths(
        event, lambda path: path.suffix.lower() == f".{REAPER_PROJECT_EXTENSION}" and path.is_file()
    )
    return dropped_paths if len(dropped_paths) == 1 else []


def _build_track_rows(project_tracks: tuple[ProjectTrack, ...]) -> list[_TrackRow]:
    """The tracks as a tree (each in the folder above it, by depth)."""
    root_rows: list[_TrackRow] = []
    rows_by_depth: dict[int, _TrackRow] = {}
    for track in project_tracks:
        row = _TrackRow(track)
        parent_row = rows_by_depth.get(track.depth - 1)
        (parent_row.children if parent_row is not None and track.depth > 0 else root_rows).append(row)
        rows_by_depth[track.depth] = row
    return root_rows
