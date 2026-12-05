"""Edit and Mix ▸ Before: generate the rough montage of an episode's rushes as a Reaper project.

The montage is laid out by `core/episode/montage/montage_plan.py` from the script's dialogs and the rushes' linked
clips, then written by `reaper_project.py`. The tab reads what it needs when it is shown and when the button is
clicked (the episode page gives it a function for that), so it is never out of date. Two sections, then the button:
Rushes (`montage_takes_choices.py`: which kinds of clip go in, and the takes' layout: a folder per kind, plain tracks
"Joe 1"… whose clips are colored by kind, or a track per rush; all remembered) and Sound design (Add: the sounds to use
of the script's sound cues, in a folder of their own; the same value as Settings ▸ General ▸ Edit and Mix), then Places
(`ui/common/montage_places_choices.py`: each place's plugins in a container switched on in that place; the layout and
routing are asked at the first Generate that needs them, also in the settings). Each
section has the colors of its tracks and folders (also in Settings ▸ General ▸ Edit and Mix). The clip margin and fades
are application settings (Settings ▸ General ▸ Edit and Mix).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from easy_saga.audio.audio_file_info import read_audio_file_info
from easy_saga.core.common.file_writing import find_free_path
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin
from easy_saga.core.reaper.au_factory_presets import list_au_factory_presets
from easy_saga.core.reaper.reaper_presets import ReaperPreset, find_preset
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.montage.montage_model import MontageOptions, MontagePlace, MontagePlan
from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.core.episode.montage.montage_plan import build_montage_plan
from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.montage.reaper_backups import back_up_reaper_project
from easy_saga.core.episode.montage.reaper_project import REAPER_PROJECT_EXTENSION, save_reaper_project
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.montage_color_buttons import MontageColorButtons
from easy_saga.ui.common.montage_places_choices import MontagePlacesChoices, ask_places_choices, build_places_options
from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    read_is_sound_design_added,
    read_is_plugins_on_folders,
    read_montage_colors,
    save_is_plugins_on_folders,
    save_is_sound_design_added,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.episode.montage.montage_names import build_montage_names
from easy_saga.ui.episode.montage.montage_takes_choices import MontageTakesChoices
from easy_saga.ui.common.reaper.reaper_settings import read_reaper_resource_folder

LAST_MONTAGE_FOLDER_SETTING = "montage/last_folder"
_VERSION_FORMAT = "_v{0}"  # a montage generated again: "Episode 1_v2.rpp", "Episode 1_v3.rpp"…


@dataclass(frozen=True)
class MontageInputs:
    """What the montage is made from, as the episode has it now."""

    episode_title: str
    dialog_lines: tuple[DialogLine, ...]
    transcripts: tuple[RushTranscript, ...]
    gains_by_path: Mapping[str, RushGain]
    sound_cues: tuple[MontageSoundCue, ...] = ()
    episode_id: str = ""
    # The plugins of each folder by (character id, setup id), the episode's own or re-used (Edit and Mix ▸ Characters).
    folder_plugins: Mapping[tuple[str, str], tuple[ReaperPlugin, ...]] = field(default_factory=dict)
    # The script's places with their plugins (Edit and Mix ▸ Places), and where each starts.
    places: tuple[MontagePlace, ...] = ()
    place_lines: PlaceLines | None = None


class MontageTab(DockableArea):
    """The montage's choices (Rushes, Sound design), a button that writes it as a Reaper project, and what it wrote."""

    project_generated = Signal(object)  # the Path of the Reaper project just written

    def __init__(self, read_inputs: Callable[[], MontageInputs]) -> None:
        super().__init__("montage.before", has_title_bar=False)
        self._read_inputs = read_inputs
        self._recording_setups = EpisodeRecordingSetups()
        self._project_folder: Path | None = None
        self.title_label = QLabel()
        set_text_role(self.title_label, "title")
        self.explanation_label = build_hint_label()
        self.generate_button = QPushButton()
        set_style_role(self.generate_button, "primary")
        self.generate_button.setEnabled(False)  # until the episode is read (when the tab is shown)
        self.generate_button.clicked.connect(self._on_generate_clicked)
        self._generated_project_path: Path | None = None
        self.open_in_reaper_button = QPushButton()
        self.open_in_reaper_button.setVisible(False)  # until a project is written
        self.open_in_reaper_button.clicked.connect(self._on_open_in_reaper_clicked)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        content = QWidget()  # in a scroll area: the sections never make the window taller
        tab_layout = QVBoxLayout(content)
        self.content_layout = tab_layout
        apply_page_margins(tab_layout)
        tab_layout.addWidget(self.title_label)
        tab_layout.addWidget(self.explanation_label)
        tab_layout.addLayout(self._build_rushes_section())
        tab_layout.addLayout(self._build_sound_design_section())
        tab_layout.addLayout(self._build_places_section())
        tab_layout.addSpacing(SPACING_M)
        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self.generate_button)
        buttons_row.addWidget(self.open_in_reaper_button)
        buttons_row.addStretch(1)
        tab_layout.addLayout(buttons_row)
        tab_layout.addWidget(self.status_label)
        tab_layout.addStretch(1)
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll_area.setWidget(content)
        body_layout = QVBoxLayout(self.area_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(scroll_area)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_project_folder(self, project_folder: Path | None) -> None:
        """The Easy Saga project's folder: a copy of every generated project goes in its backups (None: not saved
        yet, no copy)."""
        self._project_folder = project_folder

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The setups of the episode's characters: a character with several gets a folder per setup."""
        self._recording_setups = recording_setups

    def refresh(self) -> None:
        """Say what the montage would hold; the button waits for at least one clip (a take or a sound)."""
        self._show_saved_choices()
        montage_plan = self._build_plan()
        has_clips = montage_plan.count_clips() > 0
        self.generate_button.setEnabled(has_clips)
        if has_clips:
            self.status_label.setText(self._describe_plan(montage_plan))
        elif self.sound_design_check_box.isChecked():
            self.status_label.setText(
                self.tr(
                    "No clip of the rushes is linked to a dialog yet (analyse the rushes in the Rushes tab) and no "
                    "sound is to use (Sound design tab)."
                )
            )
        else:
            self.status_label.setText(
                self.tr("No clip of the rushes is linked to a dialog yet: analyse the rushes in the Rushes tab.")
            )

    def generate_reaper_project(self, project_path: Path) -> MontagePlan | None:
        """Write the montage to `project_path`; None (and a message) when it cannot be written."""
        montage_plan = self._build_plan()
        missing_presets: list[str] = []
        try:
            save_reaper_project(montage_plan, project_path, lambda plugin: _find_preset(plugin, missing_presets))
        except OSError as error:
            QMessageBox.warning(
                self,
                self.tr("Cannot write the montage"),
                self.tr("{0} could not be written:\n{1}").format(project_path.name, error),
            )
            return None
        QSettings().setValue(LAST_MONTAGE_FOLDER_SETTING, str(project_path.parent))
        self.status_label.setText(
            self.tr("Written: {0}\n{1}").format(str(project_path), self._describe_plan(montage_plan))
        )
        if missing_presets:
            missing_text = self.tr("Presets not found in Reaper's folder (default settings used): {0}").format(
                ", ".join(dict.fromkeys(missing_presets))
            )
            self.status_label.setText(self.status_label.text() + "\n" + missing_text)
        self._back_up(project_path)
        self.show_generated_project(project_path)
        self.project_generated.emit(project_path)
        return montage_plan

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Edit and Mix"))
        self.explanation_label.setText(
            self.tr("A rough montage of the episode for Reaper, in the order of the script, from what is chosen below.")
        )
        self.rushes_title_label.setText(self.tr("Rushes"))
        self.rushes_explanation_label.setText(
            self.tr(
                "A Characters folder with a folder per character (and per setup), with its good takes, bad takes and "
                "improvisations (the kinds checked below): in a folder per kind, or on plain tracks where each clip "
                'has its kind\'s color and name ("Good: …"). Every take of a dialog starts at the same time; only '
                "the first track is heard: keep the take you like. Or a track per rush, each clip at its time in "
                "the rush, with the other clips too if you like (not a take, outtakes, bloopers)."
            )
        )
        self.plugins_check_box.setText(self.tr("Set plugins on character folder track"))
        self.plugins_check_box.setToolTip(
            self.tr(
                "Each character's plugins on its folder track, and each setup's on its setup folder: chosen in "
                "Edit and Mix ▸ Characters. Reaper loads them with their default settings."
            )
        )
        self.sound_design_title_label.setText(self.tr("Sound design"))
        self.sound_design_explanation_label.setText(
            self.tr(
                "A Sound design folder with the sounds to use of each sound of the script (Sound design tab). Each "
                "sound takes its place between the dialogs; its sounds start together, one track each: only Sound 1 "
                "is heard."
            )
        )
        self.sound_design_check_box.setText(self.tr("Add"))
        self.places_title_label.setText(self.tr("Places"))
        self.places_explanation_label.setText(
            self.tr(
                "Each place of the script (Edit and Mix ▸ Places) gets a container with its plugins, named after it: "
                "its effects play while the montage is in that place and are bypassed elsewhere. Not with a track per "
                "rush, whose clips do not follow the script."
            )
        )
        self.generate_button.setText(self.tr("Generate Reaper project…"))
        self.open_in_reaper_button.setText(self.tr("Open in Reaper"))
        if self.isVisible():  # else it is read when shown (no work for the tabs never opened)
            self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """Read the episode when the tab is shown: the rushes may have been analysed meanwhile."""
        super().showEvent(event)
        self.refresh()

    def _back_up(self, project_path: Path) -> None:
        """A copy in the Easy Saga project's backups, to restore the project if it is lost (the project is written
        even when the copy fails: the status says so)."""
        if self._project_folder is None:
            return
        try:
            back_up_reaper_project(self._project_folder, self._read_inputs().episode_id, project_path, datetime.now())
        except OSError as error:
            self.status_label.setText(self.status_label.text() + "\n" + self.tr("No backup: {0}").format(error))

    def show_generated_project(self, project_path: Path | None) -> None:
        """The project Open in Reaper opens (the one just written, or the latest the episode remembers); the button
        is hidden without one, or when its file is gone."""
        self._generated_project_path = project_path if project_path is not None and project_path.is_file() else None
        self.open_in_reaper_button.setVisible(self._generated_project_path is not None)
        self.open_in_reaper_button.setToolTip(str(self._generated_project_path or ""))

    def _on_open_in_reaper_clicked(self) -> None:
        """Open the project with the app the system gives `.rpp` files: Reaper once it is installed."""
        project_path = self._generated_project_path
        if project_path is None:
            return
        if not project_path.is_file():
            QMessageBox.warning(
                self, self.tr("Open in Reaper"), self.tr("{0} no longer exists.").format(str(project_path))
            )
            self.show_generated_project(None)
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(project_path))):
            QMessageBox.warning(
                self,
                self.tr("Open in Reaper"),
                self.tr("No application opens Reaper projects on this computer: is Reaper installed?"),
            )

    def _on_generate_clicked(self) -> None:
        inputs = self._read_inputs()
        if build_places_options(inputs.places, inputs.place_lines) is not None and not ask_places_choices(self):
            return
        self.places_choices.show_saved_choices()
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            self.tr("Generate Reaper project"),
            str(self._get_default_project_path()),
            self.tr("Reaper projects (*.rpp)"),
        )
        if chosen_path:
            self.generate_reaper_project(Path(chosen_path).with_suffix(f".{REAPER_PROJECT_EXTENSION}"))

    def _build_rushes_section(self) -> QVBoxLayout:
        """Rushes: its title, what it places, the kinds of clip to include (each with its color) and the takes' layout,
        and the folders' color."""
        self.rushes_title_label = QLabel()
        set_text_role(self.rushes_title_label, "section")
        self.rushes_explanation_label = build_hint_label()
        self.takes_choices = MontageTakesChoices()
        self.takes_choices.choices_changed.connect(self.refresh)
        self.plugins_check_box = QCheckBox()
        self.plugins_check_box.setChecked(read_is_plugins_on_folders())
        self.plugins_check_box.toggled.connect(save_is_plugins_on_folders)
        kind_swatches = tuple(self.takes_choices.kind_swatches.values())
        self.character_colors = MontageColorButtons(("character_folder",), other_swatches=kind_swatches)
        self.character_colors.colors_changed.connect(self.refresh)
        section_layout = QVBoxLayout()
        section_layout.addWidget(self.rushes_title_label)
        section_layout.addWidget(self.rushes_explanation_label)
        section_layout.addWidget(self.takes_choices)
        section_layout.addWidget(self.plugins_check_box)
        section_layout.addWidget(self.character_colors)
        return section_layout

    def _build_sound_design_section(self) -> QVBoxLayout:
        """Sound design: its title, what it places, and Add (the same value as in the settings)."""
        self.sound_design_title_label = QLabel()
        set_text_role(self.sound_design_title_label, "section")
        self.sound_design_explanation_label = build_hint_label()
        self.sound_design_check_box = QCheckBox()
        self.sound_design_check_box.setChecked(read_is_sound_design_added())
        self.sound_design_check_box.toggled.connect(self._on_sound_design_toggled)
        self.sound_design_colors = MontageColorButtons(("sound_track", "sound_folder"))
        self.sound_design_colors.colors_changed.connect(self.refresh)
        section_layout = QVBoxLayout()
        section_layout.addWidget(self.sound_design_title_label)
        section_layout.addWidget(self.sound_design_explanation_label)
        section_layout.addWidget(self.sound_design_check_box)
        section_layout.addWidget(self.sound_design_colors)
        return section_layout

    def _build_places_section(self) -> QVBoxLayout:
        """Places: its title, what it places, Add and how (the same values as in the settings)."""
        self.places_title_label = QLabel()
        set_text_role(self.places_title_label, "section")
        self.places_explanation_label = build_hint_label()
        self.places_choices = MontagePlacesChoices()
        self.places_choices.choices_changed.connect(self.refresh)
        section_layout = QVBoxLayout()
        section_layout.addWidget(self.places_title_label)
        section_layout.addWidget(self.places_explanation_label)
        section_layout.addWidget(self.places_choices)
        return section_layout

    def _build_plan(self) -> MontagePlan:
        inputs = self._read_inputs()
        names = build_montage_names()
        is_sound_design_included = self.sound_design_check_box.isChecked()
        options = MontageOptions(
            clip_margin_seconds=read_clip_margin_seconds(),
            clip_fade_seconds=read_clip_fade_seconds(),
            is_good_included=self.takes_choices.is_kind_included(TakeKind.GOOD),
            is_bad_included=self.takes_choices.is_kind_included(TakeKind.BAD),
            is_improvisation_included=self.takes_choices.is_kind_included(TakeKind.IMPROVISATION),
            is_not_a_take_included=self.takes_choices.is_kind_included(TakeKind.NOT_A_TAKE),
            is_outtake_included=self.takes_choices.is_kind_included(TakeKind.OUTTAKE),
            is_blooper_included=self.takes_choices.is_kind_included(TakeKind.BLOOPER),
            is_sound_design_included=is_sound_design_included,
            takes_layout=self.takes_choices.get_takes_layout(),
            is_plugins_on_folders=self.plugins_check_box.isChecked(),
            folder_plugins=inputs.folder_plugins,
            colors=read_montage_colors(),
            places=build_places_options(inputs.places, inputs.place_lines),
        )
        sound_lengths_by_path = _read_sound_lengths(inputs.sound_cues) if is_sound_design_included else {}
        return build_montage_plan(
            inputs.dialog_lines,
            inputs.transcripts,
            inputs.gains_by_path,
            self._recording_setups,
            names,
            options,
            inputs.sound_cues,
            sound_lengths_by_path,
        )

    def _on_sound_design_toggled(self, is_checked: bool) -> None:
        save_is_sound_design_added(is_checked)
        self.refresh()

    def _show_saved_choices(self) -> None:
        """Add, the kinds, the takes' layout and the colors as saved: they may have been changed in the settings or in
        another episode's tab."""
        self.sound_design_check_box.blockSignals(True)
        self.sound_design_check_box.setChecked(read_is_sound_design_added())
        self.sound_design_check_box.blockSignals(False)
        self.takes_choices.show_saved_choices()
        self.plugins_check_box.blockSignals(True)
        self.plugins_check_box.setChecked(read_is_plugins_on_folders())
        self.plugins_check_box.blockSignals(False)
        self.character_colors.show_saved_colors()
        self.sound_design_colors.show_saved_colors()
        self.places_choices.show_saved_choices()

    def _describe_plan(self, montage_plan: MontagePlan) -> str:
        description = self.tr("{0} characters, {1} clips on {2} tracks").format(
            len(montage_plan.character_folders), montage_plan.count_clips(), len(montage_plan.list_tracks())
        )
        sound_count = montage_plan.count_sound_clips()
        if sound_count:
            description = self.tr("{0}, of which {1} sounds").format(description, sound_count)
        if montage_plan.places_folder is not None:
            place_count = sum(len(track.containers) for track in montage_plan.places_folder.tracks) + len(
                montage_plan.places_folder.containers
            )
            description = self.tr("{0}; {1} places").format(description, place_count)
        return description

    def _get_default_project_path(self) -> Path:
        """`<episode title>.rpp`, then `<episode title>_v2.rpp`, `_v3`… when it is generated again; beside the latest
        project generated for the episode, else in the last montage folder, else next to the first rush, else at
        home."""
        inputs = self._read_inputs()
        last_folder = QSettings().value(LAST_MONTAGE_FOLDER_SETTING, "", str)
        if self._generated_project_path is not None and self._generated_project_path.parent.is_dir():
            folder = self._generated_project_path.parent
        elif last_folder and Path(last_folder).is_dir():
            folder = Path(last_folder)
        elif inputs.transcripts:
            folder = Path(inputs.transcripts[0].rush_path).parent
        else:
            folder = Path.home()
        file_stem = inputs.episode_title.replace("/", "-").replace("\\", "-") or self.tr("Edit and Mix")
        return find_free_path(folder / f"{file_stem}.{REAPER_PROJECT_EXTENSION}", _VERSION_FORMAT)


def _find_preset(plugin: ReaperPlugin, missing_presets: list[str]) -> ReaperPreset | None:
    """The chosen preset's data, from Reaper's folder; a preset no longer there is noted ("ReaEQ: Mud Free")."""
    preset = find_preset(read_reaper_resource_folder(), plugin, list_au_factory_presets)
    if preset is None and plugin.preset_name:
        missing_presets.append(f"{plugin.name}: {plugin.preset_name}")
    return preset


def _read_sound_lengths(sound_cues: tuple[MontageSoundCue, ...]) -> dict[str, float]:
    """The length of every sound of the cues (its file's header); a missing or unreadable file is left out."""
    lengths_by_path: dict[str, float] = {}
    for sound_cue in sound_cues:
        for sound_path in sound_cue.sound_paths:
            if sound_path in lengths_by_path:
                continue
            try:
                lengths_by_path[sound_path] = read_audio_file_info(Path(sound_path)).duration_seconds
            except (OSError, RuntimeError):  # soundfile's errors are RuntimeErrors
                continue
    return lengths_by_path
