"""The Montage feature's Before tab: generate the rough montage of an episode's rushes as a Reaper project.

The montage is laid out by `core/episode/montage/montage_plan.py` from the script's dialogs and the rushes' linked
clips, then written by `reaper_project.py`. The tab reads what it needs when it is shown and when the button is
clicked (the episode page gives it a function for that), so it is never out of date. Two sections, then the button:
Rushes (three check boxes choose which kinds of take go in, and the takes' layout: a folder per kind, or plain tracks
"Joe 1"… whose clips are colored by kind; both remembered) and Sound design (Add: the sounds to use of the
script's sound cues, in a folder of their own; the same value as Settings ▸ General ▸ Montage). Each section has the
colors of its tracks and folders (also in Settings ▸ General ▸ Montage). The clip margin and
fades are application settings (Settings ▸ General ▸ Montage).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from easy_saga.audio.audio_file_info import read_audio_file_info
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.core.episode.montage.montage_model import MontageOptions, MontagePlan, TakesLayout
from easy_saga.core.episode.montage.montage_plan import build_montage_plan
from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.montage.reaper_project import REAPER_PROJECT_EXTENSION, save_reaper_project
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.montage_color_buttons import MontageColorButtons, MontageColorSwatch
from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    read_is_sound_design_added,
    read_montage_colors,
    read_takes_layout,
    save_is_sound_design_added,
    save_takes_layout,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, SPACING_XS, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.episode.montage.montage_names import build_montage_names

LAST_MONTAGE_FOLDER_SETTING = "montage/last_folder"
INCLUDE_GOOD_SETTING = "montage/include_good"
INCLUDE_BAD_SETTING = "montage/include_bad"
INCLUDE_IMPROVISATION_SETTING = "montage/include_improvisation"


@dataclass(frozen=True)
class MontageInputs:
    """What the montage is made from, as the episode has it now."""

    episode_title: str
    dialog_lines: tuple[DialogLine, ...]
    transcripts: tuple[RushTranscript, ...]
    gains_by_path: Mapping[str, RushGain]
    sound_cues: tuple[MontageSoundCue, ...] = ()
    episode_id: str = ""


class MontageTab(DockableArea):
    """The montage's choices (Rushes, Sound design), a button that writes it as a Reaper project, and what it wrote."""

    def __init__(self, read_inputs: Callable[[], MontageInputs]) -> None:
        super().__init__("montage.before", has_title_bar=False)
        self._read_inputs = read_inputs
        self._recording_setups = EpisodeRecordingSetups()
        self.title_label = QLabel()
        set_text_role(self.title_label, "title")
        self.explanation_label = build_hint_label()
        self.generate_button = QPushButton()
        set_style_role(self.generate_button, "primary")
        self.generate_button.setEnabled(False)  # until the episode is read (when the tab is shown)
        self.generate_button.clicked.connect(self._on_generate_clicked)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(self.title_label)
        tab_layout.addWidget(self.explanation_label)
        tab_layout.addLayout(self._build_rushes_section())
        tab_layout.addLayout(self._build_sound_design_section())
        tab_layout.addSpacing(SPACING_M)
        tab_layout.addWidget(self.generate_button, alignment=Qt.AlignmentFlag.AlignLeft)
        tab_layout.addWidget(self.status_label)
        tab_layout.addStretch(1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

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
        try:
            save_reaper_project(montage_plan, project_path)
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
        return montage_plan

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Montage"))
        self.explanation_label.setText(
            self.tr("A rough montage of the episode for Reaper, in the order of the script, from what is chosen below.")
        )
        self.rushes_title_label.setText(self.tr("Rushes"))
        self.rushes_explanation_label.setText(
            self.tr(
                "A Characters folder with a folder per character (and per setup), with its good takes, bad takes and "
                "improvisations (the kinds checked below): in a folder per kind, or on plain tracks where each clip "
                'has its kind\'s color and name ("Good: …"). Every take of a dialog starts at the same time; only '
                "the first track is heard: keep the take you like."
            )
        )
        self.good_check_box.setText(self.tr("Good takes"))
        self.bad_check_box.setText(self.tr("Bad takes"))
        self.improvisation_check_box.setText(self.tr("Improvisations"))
        self.takes_layout_label.setText(self.tr("Takes:"))
        self.layout_radios[TakesLayout.FOLDER_PER_KIND].setText(self.tr("A folder per kind"))
        self.layout_radios[TakesLayout.COLORED_CLIPS].setText(self.tr("Colored clips"))
        self.layout_radios[TakesLayout.COLORED_CLIPS].setToolTip(
            self.tr('Tracks "Joe 1", "Joe 2"… in the character\'s folder; each clip has its kind\'s color and name.')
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
        self.generate_button.setText(self.tr("Generate Reaper project…"))
        if self.isVisible():  # else it is read when shown (no work for the tabs never opened)
            self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """Read the episode when the tab is shown: the rushes may have been analysed meanwhile."""
        super().showEvent(event)
        self.refresh()

    def _on_generate_clicked(self) -> None:
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            self.tr("Generate Reaper project"),
            str(self._get_default_project_path()),
            self.tr("Reaper projects (*.rpp)"),
        )
        if chosen_path:
            self.generate_reaper_project(Path(chosen_path).with_suffix(f".{REAPER_PROJECT_EXTENSION}"))

    def _build_rushes_section(self) -> QVBoxLayout:
        """Rushes: its title, what it places, the kinds of take to include (each with its track color), and the
        folders' color."""
        self.rushes_title_label = QLabel()
        set_text_role(self.rushes_title_label, "section")
        self.rushes_explanation_label = build_hint_label()
        self.good_check_box = self._build_kind_check_box(INCLUDE_GOOD_SETTING)
        self.bad_check_box = self._build_kind_check_box(INCLUDE_BAD_SETTING)
        self.improvisation_check_box = self._build_kind_check_box(INCLUDE_IMPROVISATION_SETTING)
        self.good_color_swatch = MontageColorSwatch("good_track")
        self.bad_color_swatch = MontageColorSwatch("bad_track")
        self.improvisation_color_swatch = MontageColorSwatch("improvisation_track")
        kind_swatches = (self.good_color_swatch, self.bad_color_swatch, self.improvisation_color_swatch)
        kinds_layout = QHBoxLayout()
        kinds_layout.setSpacing(SPACING_M)
        kind_check_boxes = (self.good_check_box, self.bad_check_box, self.improvisation_check_box)
        for check_box, swatch in zip(kind_check_boxes, kind_swatches, strict=True):
            kind_layout = QHBoxLayout()
            kind_layout.setSpacing(SPACING_XS)
            kind_layout.addWidget(check_box)
            kind_layout.addWidget(swatch)
            kinds_layout.addLayout(kind_layout)
        kinds_layout.addStretch(1)
        self.character_colors = MontageColorButtons(("character_folder",), other_swatches=kind_swatches)
        self.character_colors.colors_changed.connect(self.refresh)
        section_layout = QVBoxLayout()
        section_layout.addWidget(self.rushes_title_label)
        section_layout.addWidget(self.rushes_explanation_label)
        section_layout.addLayout(kinds_layout)
        section_layout.addLayout(self._build_takes_layout_row())
        section_layout.addWidget(self.character_colors)
        return section_layout

    def _build_takes_layout_row(self) -> QHBoxLayout:
        """Takes: a folder per kind of take, or plain tracks whose clips are colored by kind (remembered)."""
        self.takes_layout_label = QLabel()
        self.layout_radios = {takes_layout: QRadioButton() for takes_layout in TakesLayout}
        self.takes_layout_group = QButtonGroup(self)
        row_layout = QHBoxLayout()
        row_layout.setSpacing(SPACING_M)
        row_layout.addWidget(self.takes_layout_label)
        for radio in self.layout_radios.values():
            self.takes_layout_group.addButton(radio)
            row_layout.addWidget(radio)
        row_layout.addStretch(1)
        self._show_saved_takes_layout()
        self.takes_layout_group.buttonToggled.connect(self._on_takes_layout_toggled)
        return row_layout

    def get_takes_layout(self) -> TakesLayout:
        """The layout whose radio is checked."""
        for takes_layout, radio in self.layout_radios.items():
            if radio.isChecked():
                return takes_layout
        return TakesLayout.FOLDER_PER_KIND

    def _show_saved_takes_layout(self) -> None:
        self.layout_radios[read_takes_layout()].setChecked(True)

    def _on_takes_layout_toggled(self, _radio: QRadioButton, is_checked: bool) -> None:
        if is_checked:  # the radio unchecked at the same time says nothing
            save_takes_layout(self.get_takes_layout())
            self.refresh()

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

    def _build_plan(self) -> MontagePlan:
        inputs = self._read_inputs()
        names = build_montage_names()
        is_sound_design_included = self.sound_design_check_box.isChecked()
        options = MontageOptions(
            clip_margin_seconds=read_clip_margin_seconds(),
            clip_fade_seconds=read_clip_fade_seconds(),
            is_good_included=self.good_check_box.isChecked(),
            is_bad_included=self.bad_check_box.isChecked(),
            is_improvisation_included=self.improvisation_check_box.isChecked(),
            is_sound_design_included=is_sound_design_included,
            takes_layout=self.get_takes_layout(),
            colors=read_montage_colors(),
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

    def _build_kind_check_box(self, setting_key: str) -> QCheckBox:
        """A check box for one kind of take, checked unless the user unchecked it last time."""
        check_box = QCheckBox()
        check_box.setChecked(QSettings().value(setting_key, True, bool))
        check_box.toggled.connect(lambda is_checked: self._on_kind_toggled(setting_key, is_checked))
        return check_box

    def _on_kind_toggled(self, setting_key: str, is_checked: bool) -> None:
        QSettings().setValue(setting_key, is_checked)
        self.refresh()

    def _on_sound_design_toggled(self, is_checked: bool) -> None:
        save_is_sound_design_added(is_checked)
        self.refresh()

    def _show_saved_choices(self) -> None:
        """Add, the takes' layout and the colors as saved: they may have been changed in the settings or in another
        episode's tab."""
        self.sound_design_check_box.blockSignals(True)
        self.sound_design_check_box.setChecked(read_is_sound_design_added())
        self.sound_design_check_box.blockSignals(False)
        self.takes_layout_group.blockSignals(True)
        self._show_saved_takes_layout()
        self.takes_layout_group.blockSignals(False)
        self.character_colors.show_saved_colors()
        self.sound_design_colors.show_saved_colors()

    def _describe_plan(self, montage_plan: MontagePlan) -> str:
        description = self.tr("{0} characters, {1} clips on {2} tracks").format(
            len(montage_plan.character_folders), montage_plan.count_clips(), len(montage_plan.list_tracks())
        )
        sound_count = montage_plan.count_sound_clips()
        if sound_count == 0:
            return description
        return self.tr("{0}, of which {1} sounds").format(description, sound_count)

    def _get_default_project_path(self) -> Path:
        """`<episode title>.rpp` in the last montage folder, else next to the first rush, else at home."""
        inputs = self._read_inputs()
        last_folder = QSettings().value(LAST_MONTAGE_FOLDER_SETTING, "", str)
        if last_folder and Path(last_folder).is_dir():
            folder = Path(last_folder)
        elif inputs.transcripts:
            folder = Path(inputs.transcripts[0].rush_path).parent
        else:
            folder = Path.home()
        file_stem = inputs.episode_title.replace("/", "-").replace("\\", "-") or self.tr("Montage")
        return folder / f"{file_stem}.{REAPER_PROJECT_EXTENSION}"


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
