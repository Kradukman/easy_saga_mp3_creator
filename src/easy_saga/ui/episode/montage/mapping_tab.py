"""Edit and Mix ▸ Mapping: the effects of a Reaper project's tracks become the episode's plugins of a character, a
setup or a place.

The project is dropped, chosen or opened from the ones the app wrote (`reaper_project_picker.py`, as in Ongoing). Every
track, folder and container with effects is listed (`plugin_mapping_table.py`), mapped to what its name says: a
character (or setup) by its name, a place of the script by its name (a container the app named after a place). Import
replaces the mapped rows' plugins in this episode (presets and settings included), seen in Edit and Mix ▸ Characters
and Places (`episode_plugin_chains.py`).
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from easy_saga.core.episode.montage.reaper_fx_reading import list_tracks_with_plugins
from easy_saga.core.episode.montage.script_places import ScriptPlace
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.episode.montage.episode_plugin_chains import EpisodePluginChains
from easy_saga.ui.episode.montage.plugin_mapping_table import PluginMappingTable
from easy_saga.ui.episode.montage.reaper_project_picker import ReaperProjectPicker


class MappingTab(DockableArea):
    """The Reaper project, its rows with effects and what each maps to, and Import."""

    def __init__(
        self,
        chains: EpisodePluginChains,
        read_places: Callable[[], list[ScriptPlace]],
        read_episode_id: Callable[[], str],
    ) -> None:
        super().__init__("montage.mapping", has_title_bar=False)
        self._chains = chains
        self._read_places = read_places
        self._recording_setups = EpisodeRecordingSetups()
        self.title_label = QLabel()
        set_text_role(self.title_label, "title")
        self.explanation_label = build_hint_label()
        self.picker = ReaperProjectPicker(self, read_episode_id, lambda: self.tr("Map a Reaper project's plugins"))
        self.picker.project_opened.connect(self.show_tracks)
        self.mapping_table = PluginMappingTable(chains.describe)
        self.import_button = QPushButton()
        set_style_role(self.import_button, "primary")
        self.import_button.clicked.connect(self.import_plugins)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(self.title_label)
        tab_layout.addWidget(self.explanation_label)
        tab_layout.addWidget(self.picker)
        tab_layout.addWidget(self.mapping_table, stretch=1)
        tab_layout.addSpacing(SPACING_M)
        actions_row = QHBoxLayout()
        actions_row.addWidget(self.import_button)
        actions_row.addStretch(1)
        tab_layout.addLayout(actions_row)
        tab_layout.addWidget(self.status_label)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """The project's characters of the episode, with their setups (after every change)."""
        self._recording_setups = recording_setups
        if self.picker.project is not None:
            self.show_tracks()

    def set_project_folder(self, project_folder: Path | None) -> None:
        """The project's folder, where the Reaper projects are looked for."""
        self.picker.set_project_folder(project_folder)

    def set_generated_projects(self, project_paths: tuple[str, ...]) -> None:
        """The Reaper projects the app made for the episode."""
        self.picker.set_generated_projects(project_paths)

    def show_tracks(self) -> None:
        """The open project's rows with effects, each mapped to what its name says."""
        project = self.picker.project
        characters, places = self._recording_setups.characters, self._read_places()
        tracks = list_tracks_with_plugins(project, characters, places) if project is not None else []
        self.mapping_table.show_tracks(tracks, characters, places)
        self.status_label.setText(
            self.tr("No track of this project has effects.") if project is not None and not tracks else ""
        )
        self.import_button.setEnabled(bool(tracks))

    def import_plugins(self) -> None:
        """The mapped rows' plugins become this episode's (Characters, Places)."""
        chains = self.mapping_table.get_chains()
        if not chains:
            self.status_label.setText(self.tr("Map a row to a character, a setup or a place first."))
            return
        self._chains.import_chains(chains)
        self.status_label.setText(self.tr("Plugins imported for {0} characters, setups or places.").format(len(chains)))

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Edit and Mix ▸ Mapping"))
        self.explanation_label.setText(
            self.tr(
                "Drop here a Reaper project (or choose it, or double-click one the app wrote below). Every track, "
                "folder and container with effects is listed with what its name says it is for: a character, one of "
                "its setups, or a place of the script. Click a cell of Maps to to change it. Import gives them their "
                "plugins in this episode, with their presets and settings (Edit and Mix ▸ Characters and Places)."
            )
        )
        self.import_button.setText(self.tr("Import the plugins"))
        self.import_button.setEnabled(bool(self.mapping_table.tracks_table.rows))
