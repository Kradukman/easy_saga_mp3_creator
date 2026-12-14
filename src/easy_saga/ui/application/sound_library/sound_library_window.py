"""View ▸ Sound library…: the folders of sounds shared by every project, scanned, analysed and tagged.

The user adds folders (Add folder…, or a drop of folders or audio files anywhere on the window); they are remembered
(`library_folders_setting.py`). What they hold (`library_content.py`) is shown at once from the saved list, then
scanned again in the background. Left: the tree of the folders; right: the sounds of the selected folder and of its
subfolders, with their tags; below, a player (`ui/common/audio_player_block.py`, the Rushes tab's) for the sound
clicked: Space or Play plays it, a double-click plays it at once, "Auto play" (remembered) plays each sound clicked or
reached with the arrow keys. Hiding the window pauses it. A drag up or down on its waveform changes the sound's
volume, remembered with the sound (`LibraryContent.set_gain`; the file is never changed). Beside the player, the
selected sounds' tags, editable (`sound_tags_editor.py`): each change is kept as the sounds' correction at once.

Analyze all, or right-click a folder ▸ Analyze: the sounds not analysed yet go through both sound models, one at a
time (`sound_analysis_queue.py`); each shows its tags when done, and the tags are written to Reaper at the end
(`reaper_export.py`). Right-click sounds ▸ Edit tags… corrects them (`tag_edit_dialog.py`); close sounds learn from
it. Analysis settings… (also Tools ▸ Sound analysis…): the models, how tags are chosen, Reaper.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.application.sound_library.file_name_words import cut_pieces
from easy_saga.core.application.sound_library.library_index import needs_analysis
from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound, SoundAnalysis
from easy_saga.core.application.sound_library.sound_tagging import SoundTagging, make_correction
from easy_saga.core.application.sound_library.tag_corrections import TagCorrection
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.ui.application.sound_library.library_content import LibraryContent
from easy_saga.ui.application.sound_library.library_folder_drop import get_dropped_library_folders
from easy_saga.ui.application.sound_library.library_folder_tree import LibraryFolderTree
from easy_saga.ui.application.sound_library.library_folders_setting import (
    add_library_folder,
    list_library_folders,
    remove_library_folder,
)
from easy_saga.ui.application.sound_library.library_sound_list import LibrarySoundList
from easy_saga.ui.application.sound_library.reaper_export import export_to_reaper
from easy_saga.ui.application.sound_library.sound_analysis_dialog import SoundAnalysisDialog
from easy_saga.ui.application.sound_library.sound_analysis_queue import SoundAnalysisQueue
from easy_saga.ui.application.sound_library.sound_tags_editor import SoundTagsEditor
from easy_saga.ui.application.sound_library.tag_edit_dialog import TagEditDialog
from easy_saga.ui.common.audio_block import install_space_to_play
from easy_saga.ui.common.audio_player_block import AudioPlayerBlock
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.file_drop import FileDrop
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.sound_analysis_settings import (
    get_analysis_model_names,
    get_fusion_settings,
    get_user_glossary,
)
from easy_saga.ui.common.sound_models import are_sound_models_downloaded
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import build_separator, set_style_role, set_text_role
from easy_saga.ui.common.window_display import show_in_front

_WINDOW_SIZE = (1100, 780)
_TREE_WIDTH, _SOUND_LIST_WIDTH = 320, 780
_SOUND_SIDE_HEIGHTS = [450, 200]
AUTO_PLAY_SETTING = "sound_library/auto_play"
ScriptTextsGetter = Callable[[], tuple[list[str], frozenset[str]]]
_TAGS_EDITOR_WIDTH = 260


class SoundLibraryWindow(QDialog):
    """View ▸ Sound library…: the folders of sounds shared by every project, scanned, analysed and tagged."""

    def __init__(self, parent: QWidget, get_script_texts: ScriptTextsGetter = lambda: ([], frozenset())) -> None:
        """`get_script_texts`: the open project's sound-design lines and characters' names (for Words to check)."""
        super().__init__(parent)
        self._get_script_texts = get_script_texts
        self.content = LibraryContent(self)
        self.analysis_queue = SoundAnalysisQueue(self)
        self.analysis_dialog = SoundAnalysisDialog(self)
        self._failed_count = 0
        self.add_folder_button = QPushButton()
        self.remove_folder_button = QPushButton()
        self.rescan_button = QPushButton()
        self.analyze_all_button = QPushButton()
        self.stop_button = QPushButton()
        self.settings_button = QPushButton()
        self.drop_hint_label = QLabel()
        self.summary_label = QLabel()
        self.analysis_progress_bar = QProgressBar()
        self.folder_tree = LibraryFolderTree()
        self.sound_list = LibrarySoundList()
        self.player = AudioPlayerBlock()
        self.tags_editor = SoundTagsEditor()
        self.auto_play_checkbox = QCheckBox()
        self.auto_play_checkbox.setChecked(QSettings().value(AUTO_PLAY_SETTING, False, type=bool))
        self.player.header_layout.addWidget(self.auto_play_checkbox)
        install_space_to_play(self)  # Space: the player
        self._build_layout()
        self.drop_watcher = FileDrop(self, get_dropped_library_folders)
        for list_viewport in (self.folder_tree.viewport(), self.sound_list.viewport()):
            self.drop_watcher.watch(list_viewport)
        self._connect_signals()
        self.resize(*_WINDOW_SIZE)
        self.retranslate()
        self._show_analysis_availability()
        follow_changes(self, on_language_change=self.retranslate)

    def show_window(self) -> None:
        """Show the window: the saved list at once, then every library folder scanned again."""
        show_in_front(self)
        self.rescan_library()

    def show_analysis_settings(self) -> None:
        """Show Tools ▸ Sound analysis…."""
        self.analysis_dialog.show_dialog()

    def rescan_library(self) -> None:
        """Show the library's folders and scan them again."""
        library_folders = list_library_folders()
        self.folder_tree.show_library_folders(library_folders)
        self.content.show_and_scan(library_folders)

    def add_folders(self, folder_paths: list[Path]) -> None:
        """Add these folders to the library (those already in it are skipped) and scan them."""
        added_folders = [folder_path for folder_path in folder_paths if add_library_folder(folder_path)]
        if not added_folders:
            return
        library_folders = list_library_folders()
        self.folder_tree.show_library_folders(library_folders)  # a folder holding listed ones replaced them
        self.content.scan_new_folders(library_folders, added_folders)

    def analyze_all(self) -> None:
        """Analyse the sounds of every library folder."""
        for library_folder in self.content.list_folders():
            self.analyze_folder(library_folder)

    def analyze_folder(self, folder: LibraryFolder) -> None:
        """Analyse the sounds of `folder` and of its subfolders not analysed yet (nothing without the models)."""
        if are_sound_models_downloaded():
            sounds = self.content.list_sounds_to_analyse(folder, get_analysis_model_names())
            self.analysis_queue.add_sounds(self.content.add_name_words(sounds, get_user_glossary()))

    def analyze_sounds(self, sound_paths: list[Path]) -> None:
        """Analyse these sounds, even if they already were (right-click a sound ▸ Analyze)."""
        if are_sound_models_downloaded():
            sounds = self.content.find_sounds(sound_paths)
            self.analysis_queue.add_sounds(self.content.add_name_words(sounds, get_user_glossary()))

    def edit_tags(self, sound_paths: list[Path]) -> None:
        """Right-click sounds ▸ Edit tags…: the user's answer becomes each sound's correction."""
        sounds = self.content.find_sounds(sound_paths)
        tagging = self.content.build_tagging(get_fusion_settings())
        shown_tags = list(dict.fromkeys(tag for sound in sounds for tag in tagging.get_tags(sound)))
        tag_dialog = TagEditDialog(shown_tags, len(sounds), self)
        if sounds and tag_dialog.exec() == QDialog.DialogCode.Accepted:
            self._correct_tags(sounds, tag_dialog.get_removed_tags(), tag_dialog.get_added_tags())
        tag_dialog.deleteLater()

    def is_scanning(self) -> bool:
        """True while a folder is scanned."""
        return self.content.is_scanning()

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Sound library"))
        self.add_folder_button.setText(self.tr("Add folder…"))
        self.add_folder_button.setToolTip(self.tr("Add a folder of sounds; its subfolders are scanned too."))
        self.remove_folder_button.setText(self.tr("Remove folder"))
        self.remove_folder_button.setToolTip(
            self.tr("Take the selected folder out of the library (no file is deleted).")
        )
        self.rescan_button.setText(self.tr("Rescan"))
        self.rescan_button.setToolTip(self.tr("Scan every folder again, for the sounds added or removed since."))
        self.analyze_all_button.setText(self.tr("Analyze all"))
        self.stop_button.setText(self.tr("Stop"))
        self.stop_button.setToolTip(self.tr("Stop the analysis after the sound being analysed."))
        self.settings_button.setText(self.tr("Analysis settings…"))
        self.settings_button.setToolTip(self.tr("The sound models, how the tags are chosen, and Reaper."))
        self.drop_hint_label.setText(self.tr("Drop folders or audio files here."))
        self.auto_play_checkbox.setText(self.tr("Auto play"))
        self.auto_play_checkbox.setToolTip(
            self.tr("Play each sound as soon as it is clicked or reached with the arrows.")
        )
        self.folder_tree.retranslate()
        self.sound_list.retranslate()
        self._show_analysis_availability()
        self._update_summary()

    def _build_layout(self) -> None:
        set_style_role(self.add_folder_button, "primary")
        self.remove_folder_button.setEnabled(False)  # until a folder is selected
        self.stop_button.setVisible(False)  # while analysing
        self.analysis_progress_bar.setVisible(False)
        set_text_role(self.drop_hint_label, "muted")
        set_text_role(self.summary_label, "muted")
        button_row = QHBoxLayout()
        for button in (self.add_folder_button, self.remove_folder_button, self.rescan_button):
            button_row.addWidget(button)
        button_row.addWidget(build_separator())
        for button in (self.analyze_all_button, self.stop_button, self.settings_button):
            button_row.addWidget(button)
        button_row.addWidget(self.drop_hint_label, stretch=1)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.folders_area = DockableArea("library.folders", content=self.folder_tree)
        splitter.addWidget(self.folders_area.home)
        player_widget = QWidget()
        player_row = QHBoxLayout(player_widget)
        player_row.setContentsMargins(0, 0, 0, 0)
        player_row.addWidget(self.player, stretch=1)
        self.tags_editor.setFixedWidth(_TAGS_EDITOR_WIDTH)
        player_row.addWidget(self.tags_editor)
        self.sounds_area = DockableArea("library.sounds", content=self.sound_list)
        self.player_area = DockableArea("library.player", content=player_widget)
        sound_side = QSplitter(Qt.Orientation.Vertical)
        sound_side.addWidget(self.sounds_area.home)
        sound_side.addWidget(self.player_area.home)
        sound_side.setStretchFactor(0, 1)
        remember_splitter_sizes(sound_side, "sound_library/player_splitter_state", _SOUND_SIDE_HEIGHTS)
        splitter.addWidget(sound_side)
        remember_splitter_sizes(splitter, "sound_library/splitter_state", [_TREE_WIDTH, _SOUND_LIST_WIDTH])
        status_row = QHBoxLayout()
        status_row.addWidget(self.summary_label, stretch=1)
        status_row.addWidget(self.analysis_progress_bar)
        window_layout = QVBoxLayout(self)
        apply_dialog_margins(window_layout)
        window_layout.addLayout(button_row)
        window_layout.addWidget(splitter, stretch=1)
        window_layout.addLayout(status_row)

    def _connect_signals(self) -> None:
        self.add_folder_button.clicked.connect(self._on_add_folder_clicked)
        self.remove_folder_button.clicked.connect(self._on_remove_folder_clicked)
        self.rescan_button.clicked.connect(self.rescan_library)
        self.analyze_all_button.clicked.connect(self.analyze_all)
        self.stop_button.clicked.connect(self.analysis_queue.stop)
        self.settings_button.clicked.connect(self.show_analysis_settings)
        self.drop_watcher.files_dropped.connect(self.add_folders)
        self.folder_tree.folder_selected.connect(self._on_folder_selected)
        self.folder_tree.analysis_requested.connect(self.analyze_folder)
        self.sound_list.sounds_analysis_requested.connect(self.analyze_sounds)
        self.sound_list.tags_edit_requested.connect(self.edit_tags)
        self.sound_list.current_sound_changed.connect(self._on_current_sound_changed)
        self.sound_list.itemSelectionChanged.connect(self._show_selected_tags)
        self.tags_editor.tags_edited.connect(self._on_tags_edited)
        self.sound_list.sound_double_clicked.connect(partial(self._load_in_player, play=True))
        self.player.gain_changed.connect(self._on_player_gain_changed)
        self.auto_play_checkbox.toggled.connect(lambda is_checked: QSettings().setValue(AUTO_PLAY_SETTING, is_checked))
        self.content.folder_listed.connect(self.folder_tree.show_scanned_folder)
        self.content.content_changed.connect(self._update_summary)
        self.analysis_queue.sound_analysed.connect(self._on_sound_analysed)
        self.analysis_queue.progressed.connect(self._on_analysis_progressed)
        self.analysis_queue.finished.connect(self._on_analysis_finished)
        self.analysis_dialog.models_box.models_downloaded.connect(self._show_analysis_availability)
        self.analysis_dialog.tag_settings_box.tags_changed.connect(self._on_tag_settings_changed)
        self.analysis_dialog.tag_settings_box.words_changed.connect(self._on_tag_settings_changed)
        self.analysis_dialog.reaper_export_requested.connect(self._export_to_reaper)
        self.analysis_dialog.unknown_words_box.set_texts_getter(self._list_texts_to_check)

    def _on_add_folder_clicked(self) -> None:
        library_folders = list_library_folders()
        start_folder = str(library_folders[-1].parent) if library_folders else ""
        chosen_folder = QFileDialog.getExistingDirectory(self, self.tr("Add a folder of sounds"), start_folder)
        if chosen_folder:
            self.add_folders([Path(chosen_folder)])

    def _on_current_sound_changed(self, sound_path: Path) -> None:
        self._load_in_player(sound_path, play=self.auto_play_checkbox.isChecked())

    def _load_in_player(self, sound_path: Path, play: bool) -> None:
        """The sound in the player, with the volume changes kept for it."""
        sounds = self.content.find_sounds([sound_path])
        gain_passages = sounds[0].gain_passages if sounds else ()
        gain = RushGain(tuple(GainPassage(*passage) for passage in gain_passages))
        self.player.load(sound_path, play=play, gain=gain)

    def _on_player_gain_changed(self, sound_path: Path, rush_gain: RushGain) -> None:
        passages = tuple(
            (passage.start_seconds, passage.end_seconds, passage.gain_db) for passage in rush_gain.passages
        )
        self.content.set_gain(sound_path, passages)

    def _on_remove_folder_clicked(self) -> None:
        library_folder = self.folder_tree.get_selected_library_folder()
        if library_folder is None:
            return
        remove_library_folder(library_folder)
        library_folders = list_library_folders()
        self.folder_tree.show_library_folders(library_folders)
        self.content.forget_folders_not_in(library_folders)

    def _on_folder_selected(self, library_folder: LibraryFolder | None) -> None:
        self.sound_list.show_folder(library_folder, self.content.build_tagging(get_fusion_settings()))
        self.remove_folder_button.setEnabled(self.folder_tree.get_selected_library_folder() is not None)

    def _on_sound_analysed(self, sound: LibrarySound, analysis: SoundAnalysis) -> None:
        listed_sound = self.content.set_analysis(sound, analysis)
        if listed_sound is not None:
            tagging = self.content.build_tagging(get_fusion_settings())
            self.sound_list.show_sound_tags(sound.path, tagging.get_tags(listed_sound))

    def _on_analysis_progressed(self, done_count: int, asked_count: int) -> None:
        is_analysing = self.analysis_queue.is_running()
        self.analysis_progress_bar.setVisible(is_analysing)
        self.stop_button.setVisible(is_analysing)
        self.analysis_progress_bar.setMaximum(max(1, asked_count))
        self.analysis_progress_bar.setValue(done_count)
        self._update_summary()

    def _on_analysis_finished(self, failed_count: int) -> None:
        self._failed_count = failed_count
        self.analysis_progress_bar.setVisible(False)
        self.stop_button.setVisible(False)
        self.content.save_now()
        self._export_to_reaper()
        self._update_summary()

    def _on_tag_settings_changed(self) -> None:
        """New tag settings: the shown tags are chosen again from the saved scores, and written to Reaper."""
        self._show_new_tags()
        self._update_summary()

    def _show_new_tags(self) -> None:
        """The tags may have changed anywhere (settings, corrections that sounds alike learn from): shown again in
        place, the selection kept; written to Reaper."""
        tagging = self.content.build_tagging(get_fusion_settings())
        for sound in self.content.find_sounds(self.sound_list.list_shown_paths()):
            is_tagged = sound.analysis is not None or sound.correction is not None
            self.sound_list.show_sound_tags(sound.path, tagging.get_tags(sound), is_tagged)
        # Next pass: the change may come from the tags editor, still inside the signal of the item it edits.
        QTimer.singleShot(0, self._show_selected_tags)
        self._export_to_reaper()

    def _show_selected_tags(self) -> None:
        sounds = self.content.find_sounds(self.sound_list.get_selected_paths())
        tagging = self.content.build_tagging(get_fusion_settings())
        shown_tags = list(dict.fromkeys(tag for sound in sounds for tag in tagging.get_tags(sound)))
        self.tags_editor.show_tags(shown_tags, is_enabled=bool(sounds))

    def _on_tags_edited(self, removed_tags: list[str], added_tags: list[str]) -> None:
        self._correct_tags(self.content.find_sounds(self.sound_list.get_selected_paths()), removed_tags, added_tags)

    def _correct_tags(self, sounds: list[LibrarySound], removed_tags: list[str], added_tags: list[str]) -> None:
        """Keep the change as each sound's correction, then show the tags again (sounds alike learn from it)."""
        tagging = self.content.build_tagging(get_fusion_settings())
        self.content.set_corrections(build_corrections(sounds, tagging, removed_tags, added_tags))
        self._show_new_tags()

    def _list_texts_to_check(self) -> tuple[list[str], frozenset[str]]:
        """The library's file and folder names, and the project's sound-design lines (Words to check)."""
        script_texts, character_names = self._get_script_texts()
        ignored_words = frozenset(piece for name in character_names for piece in cut_pieces(name))
        return [*self.content.list_name_texts(), *script_texts], ignored_words

    def _export_to_reaper(self) -> None:
        tagging = self.content.build_tagging(get_fusion_settings())
        self.analysis_dialog.show_reaper_state(export_to_reaper(self.content.list_folders(), tagging))

    def _show_analysis_availability(self) -> None:
        are_models_ready = are_sound_models_downloaded()
        self.analyze_all_button.setEnabled(are_models_ready)
        self.folder_tree.set_analysis_available(are_models_ready)
        self.sound_list.set_analysis_available(are_models_ready)
        self.analyze_all_button.setToolTip(
            self.tr("Tag the sounds not analysed yet.")
            if are_models_ready
            else self.tr("Download the sound models first: Analysis settings…")
        )

    def _update_summary(self) -> None:
        library_folders = self.content.list_folders()
        if not library_folders and not self.content.is_scanning():
            self.summary_label.setText(self.tr("No folder yet: add one, or drop one here."))
            return
        model_names = get_analysis_model_names()
        all_sounds = [sound for folder in library_folders for sound in folder.list_all_audio_files()]
        analysed_count = sum(1 for sound in all_sounds if not needs_analysis(sound, model_names))
        summary_text = self.tr("Folders: {0} · Sounds: {1} · Analysed: {2}").format(
            sum(folder.count_folders() for folder in library_folders), len(all_sounds), analysed_count
        )
        if self.content.is_scanning():
            summary_text = self.tr("{0} (scanning…)").format(summary_text)
        if self.analysis_queue.is_running():
            summary_text = self.tr("{0} · Analysing {1} / {2}…").format(
                summary_text, self.analysis_progress_bar.value(), self.analysis_progress_bar.maximum()
            )
        elif self._failed_count:
            summary_text = self.tr("{0} · {1} sounds could not be read").format(summary_text, self._failed_count)
        self.summary_label.setText(summary_text)


def build_corrections(
    sounds: list[LibrarySound], tagging: SoundTagging, removed_tags: list[str], added_tags: list[str]
) -> dict[Path, TagCorrection | None]:
    """Each sound's new correction: its tags without the removed ones, with the added ones, against what the models,
    the name and the close sounds give it."""
    removed_keys = {tag.casefold() for tag in removed_tags}
    corrections = {}
    for sound in sounds:
        wanted_tags = [tag for tag in tagging.get_tags(sound) if tag.casefold() not in removed_keys] + added_tags
        corrections[sound.path] = make_correction(tagging.get_tags_before_own_correction(sound), wanted_tags)
    return corrections
