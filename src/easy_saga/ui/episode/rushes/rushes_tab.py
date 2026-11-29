"""The Rushes tab of an episode: its audio files, one block each (waveform + controller), in a scrolling list.

`RushesTab` only assembles: `RushLoading` (drops, dialog, background reading), one `RushBlock` per rush,
`RushesTranscripts` (speech to text of each rush), `RushesVoices` (the voices of each rush) and `DialogLinking`
(each clip linked to a script dialog).
Its header's "Automatic analysis" menu holds "Analyse new rushes automatically" and "Analyse completeness
automatically" (app settings, off by default). It keeps the order, refuses a
file already open, removes a block on request, lets one rush sound at a time,
and sends Space to the active block (the last one used).
"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QHideEvent, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.audio.audio_file_info import AudioFileInfo
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.ui.common.ai_models import (
    get_automatic_analysis_text,
    get_automatic_analysis_tooltip,
    get_automatic_completeness_text,
    get_automatic_completeness_tooltip,
    is_automatic_analysis_enabled,
    is_automatic_completeness_enabled,
    set_automatic_analysis_enabled,
    set_automatic_completeness_enabled,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.spread_calls import SpreadCalls
from easy_saga.ui.common.theme.spacing import SPACING_M, apply_page_margins
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.rush_block import RushBlock
from easy_saga.core.episode.rushes.character_completeness import CharacterCompleteness, measure_completeness
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.ui.episode.rushes.dialog_linking import DialogLinking
from easy_saga.ui.episode.rushes.missing_dialogs_dialog import MissingDialogsDialog
from easy_saga.ui.episode.rushes.rush_loading import RushLoading
from easy_saga.ui.episode.rushes.rushes_transcripts import RushesTranscripts
from easy_saga.ui.episode.rushes.rushes_voices import RushesVoices


class RushesTab(QWidget):
    """The episode's rushes; drops and "Open rushes…" add blocks at the bottom, × removes one."""

    rushes_changed = Signal()  # a rush or a transcript was added or removed (the project saves them)
    speech_settings_requested = Signal()  # a rush's link to Tools > Rush analysis…
    script_line_requested = Signal(int)  # a clip's dialog double-clicked: show this analysis line in the script
    dialog_lines_changed = Signal()  # the script's dialogs changed (the Characters tab lists them)
    preparation_changed = Signal()  # a saved rush was read, or the linking ended (`is_preparing` may have changed)

    def __init__(
        self,
        rush_paths: tuple[str, ...] = (),
        rush_transcripts: tuple[RushTranscript, ...] = (),
        rush_gains: tuple[tuple[str, RushGain], ...] = (),
    ) -> None:
        super().__init__()
        self.setObjectName("RushesTab")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)  # for the drop outline
        self.blocks: list[RushBlock] = []
        self._active_block: RushBlock | None = None
        self._saved_gains = dict(rush_gains)  # until the saved rushes have their blocks
        # The saved rushes get their blocks when the episode is first opened (`prepare`), or when this tab is shown.
        self._waiting_saved_paths: tuple[str, ...] | None = rush_paths or None
        self._build_widgets()
        self._build_layout()
        self.loading = RushLoading(self)
        self.loading.watch_drops_on(self.scroll_area.viewport())
        self._connect_loading()
        self.transcripts = RushesTranscripts(self, self.find_block, lambda: self.blocks, rush_transcripts)
        self.transcripts.transcripts_changed.connect(self.rushes_changed)
        self.transcripts.speech_settings_requested.connect(self.speech_settings_requested)
        self.marks_drawing = SpreadCalls(self)  # the rushes' marks, drawn again one at a time
        self.dialog_linking = DialogLinking(
            self, self.get_rush_transcripts, self.set_transcript, self._set_dialog_lines
        )
        self.voices = RushesVoices(self, self.find_block, lambda: self.blocks)
        self.voices.settings_requested.connect(self.speech_settings_requested)
        self.transcripts.transcript_finished.connect(lambda _rush_path, _is_asked: self.dialog_linking.schedule())
        self.dialog_linking.linking_finished.connect(self.preparation_changed)
        self.dialog_linking.signature_changed.connect(self.rushes_changed)  # saved with the episode
        self.transcripts.transcript_finished.connect(self.voices.on_transcribed)
        play_pause_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        play_pause_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        play_pause_shortcut.activated.connect(self.toggle_active_rush)
        self._update_hint()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_rush_paths(self) -> tuple[str, ...]:
        """The episode's rush files, in order: what the project saves."""
        if self._waiting_saved_paths is not None:
            return self._waiting_saved_paths
        return tuple(str(block.rush_path) for block in self.blocks)

    def get_rush_transcripts(self) -> tuple[RushTranscript, ...]:
        """The rushes' transcripts: what the project saves."""
        return self.transcripts.get_transcripts(are_blocks_created=self._waiting_saved_paths is None)

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """The episode's script: the clips are linked to its dialogs."""
        self.dialog_linking.set_script(analyzed_script)

    def set_project_characters(self, project_characters: tuple[ProjectCharacter, ...]) -> None:
        """The project's characters and their actors: a voice never takes another actor's character."""
        self.dialog_linking.set_project_characters(project_characters)

    def prepare(self) -> None:
        """The episode is opened: build the saved rushes' blocks now, so the tab is ready when clicked (their files are
        read in the background, then the clips are linked: `is_preparing` until then)."""
        self._create_saved_blocks()
        self.preparation_changed.emit()

    def is_preparing(self) -> bool:
        """Saved rushes still to build or to read, or the linking of the clips going on."""
        return (
            self._waiting_saved_paths is not None
            or any(self.loading.is_loading(block.rush_path) for block in self.blocks)
            or self.dialog_linking.is_running()
        )

    def count_rushes_read(self) -> tuple[int, int]:
        """(rushes read or missing, rushes) of the episode."""
        if self._waiting_saved_paths is not None:
            return 0, len(self._waiting_saved_paths)
        read_count = sum(1 for block in self.blocks if not self.loading.is_loading(block.rush_path))
        return read_count, len(self.blocks)

    def refresh_completeness(self) -> None:
        """Each rush's characters: how much of them is recorded in the episode (the takes of every rush), for the
        rushes analysed (Analyse completeness, or automatically); the others offer their button."""
        transcripts = self.get_rush_transcripts()
        dialog_lines = self.dialog_linking.dialog_lines
        is_automatic = is_automatic_completeness_enabled()
        for block in self.blocks:
            speakers = block.characters_label.get_speakers()
            is_shown = is_automatic or block.is_completeness_asked
            if is_shown:
                block.characters_label.show_completeness(measure_completeness(transcripts, dialog_lines, speakers))
            else:
                block.characters_label.clear_completeness()
            block.completeness_button.setVisible(not is_shown and bool(speakers))

    def _on_automatic_completeness_toggled(self, is_enabled: bool) -> None:
        set_automatic_completeness_enabled(is_enabled)
        self.refresh_completeness()

    def show_missing_dialogs(self, completeness: CharacterCompleteness) -> MissingDialogsDialog:
        """A character clicked in a rush's header: its dialogs still to record (not modal)."""
        missing_dialogs_dialog = MissingDialogsDialog(completeness, self)
        missing_dialogs_dialog.script_line_requested.connect(self.script_line_requested)
        missing_dialogs_dialog.finished.connect(missing_dialogs_dialog.deleteLater)
        missing_dialogs_dialog.show()
        return missing_dialogs_dialog

    def start_waiting_rushes(self) -> None:
        """A model was downloaded or chosen, or the automatic analysis turned on: the rushes that wait start."""
        self.transcripts.start_waiting_rushes()
        self.voices.start_waiting_rushes()

    def set_transcript(self, transcript: RushTranscript) -> None:
        """A rush's transcript changed elsewhere (the linking, the Characters tab): show it and save it.

        Not while that rush is being transcribed: its new transcript will come instead."""
        block = self.find_block(Path(transcript.rush_path))
        if block is None or not block.transcript_panel.can_add_line():
            return
        block.transcript_panel.show_transcript(transcript)
        self.rushes_changed.emit()

    def get_rush_gains(self) -> tuple[tuple[str, RushGain], ...]:
        """The rushes' volume changes (rush path, gain): what the project saves."""
        if self._waiting_saved_paths is not None:
            return tuple(self._saved_gains.items())
        return tuple(
            (str(block.rush_path), block.volume.rush_gain)
            for block in self.blocks
            if block.volume.rush_gain.is_changed()
        )

    def get_rush_gain(self, rush_path: Path) -> RushGain:
        block = self.find_block(rush_path)
        return block.volume.rush_gain if block is not None else RushGain()

    def set_rush_gain(self, rush_path: Path, rush_gain: RushGain, is_finished: bool = True) -> None:
        """A rush's volume changed elsewhere (a clip of the Characters tab): shown, played, saved."""
        block = self.find_block(rush_path)
        if block is not None:
            block.volume.set_gain(rush_gain)
            if is_finished:
                self.rushes_changed.emit()

    def get_transcript(self, rush_path: Path) -> RushTranscript | None:
        block = self.find_block(rush_path)
        return block.transcript_panel.get_transcript() if block is not None else None

    def find_block(self, rush_path: Path) -> RushBlock | None:
        return next((block for block in self.blocks if block.rush_path == rush_path), None)

    def add_rush_files(self, rush_paths: list[Path]) -> None:
        """Add a block per new file and read it; a file already open is only scrolled into view."""
        self._create_saved_blocks()
        added_count = 0
        for rush_path in rush_paths:
            existing_block = self.find_block(rush_path)
            if existing_block is not None:
                self.scroll_area.ensureWidgetVisible(existing_block)
                continue
            self._add_block(rush_path).show_loading()
            self.loading.open_rush_file(rush_path)
            added_count += 1
        if added_count:
            self.scroll_area.ensureWidgetVisible(self.blocks[-1])
            self.rushes_changed.emit()

    def remove_block(self, block: RushBlock) -> None:
        """Remove a rush from the episode (the file itself is kept)."""
        self.loading.forget(block.rush_path)
        self.transcripts.forget_block(block)
        self.voices.forget_block(block)
        self._discard_block(block)
        self.refresh_completeness()  # its takes no longer count
        self.rushes_changed.emit()

    def toggle_active_rush(self) -> None:
        """Space: play / pause the last rush used (the first one if none was used yet)."""
        target_block = self._active_block or next((block for block in self.blocks if block.is_loaded()), None)
        if target_block is not None:
            target_block.toggle_play_pause()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.automatic_analysis_action.setChecked(
            is_automatic_analysis_enabled()
        )  # maybe changed in Tools > Rush analysis…
        self.automatic_completeness_action.setChecked(is_automatic_completeness_enabled())  # maybe in another episode
        self._create_saved_blocks()

    def hideEvent(self, event: QHideEvent) -> None:
        """Another tab or episode is shown: the rushes stop sounding."""
        for block in self.blocks:
            block.pause()
        super().hideEvent(event)

    def retranslate(self) -> None:
        self.automatic_button.setText(self.tr("Automatic analysis"))
        self.automatic_button.setToolTip(self.tr("What is analysed without a click on the rush"))
        self.automatic_analysis_action.setText(get_automatic_analysis_text())
        self.automatic_analysis_action.setToolTip(get_automatic_analysis_tooltip())
        self.automatic_completeness_action.setText(get_automatic_completeness_text())
        self.automatic_completeness_action.setToolTip(get_automatic_completeness_tooltip())
        self.open_button.setText(self.tr("Open rushes…"))
        self.open_button.setToolTip(self.tr("Choose audio files (or drop them on this tab)"))
        self.hint_label.setText(self.tr("Drop audio files here (WAV, AIFF, MP3, FLAC, OGG)"))

    def _build_widgets(self) -> None:
        # "Automatic analysis ▾": the two automatic options, in a menu (two checkboxes would widen the tab too much).
        automatic_menu = QMenu(self)
        automatic_menu.setToolTipsVisible(True)
        self.automatic_analysis_action = automatic_menu.addAction("")  # the same setting as in Tools > Rush analysis…
        self.automatic_analysis_action.setCheckable(True)
        self.automatic_analysis_action.setChecked(is_automatic_analysis_enabled())
        self.automatic_analysis_action.toggled.connect(set_automatic_analysis_enabled)
        self.automatic_completeness_action = automatic_menu.addAction("")
        self.automatic_completeness_action.setCheckable(True)
        self.automatic_completeness_action.setChecked(is_automatic_completeness_enabled())
        self.automatic_completeness_action.toggled.connect(self._on_automatic_completeness_toggled)
        self.automatic_button = QToolButton()
        self.automatic_button.setMenu(automatic_menu)
        self.automatic_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.open_button = QPushButton()
        self.hint_label = QLabel()
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)
        set_text_role(self.hint_label, "muted")
        self.blocks_container = QWidget()
        self.blocks_layout = QVBoxLayout(self.blocks_container)
        self.blocks_layout.setContentsMargins(0, 0, 0, 0)
        self.blocks_layout.setSpacing(SPACING_M)
        self.blocks_layout.addStretch(1)  # the blocks stay at the top
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setWidget(self.blocks_container)

    def _build_layout(self) -> None:
        header_layout = QHBoxLayout()
        header_layout.addStretch(1)
        header_layout.addWidget(self.automatic_button)
        header_layout.addWidget(self.open_button)
        tab_layout = QVBoxLayout(self)
        apply_page_margins(tab_layout)
        tab_layout.addLayout(header_layout)
        tab_layout.addWidget(self.hint_label, stretch=1)
        tab_layout.addWidget(self.scroll_area, stretch=1)

    def _connect_loading(self) -> None:
        self.open_button.clicked.connect(self.loading.choose_rush_files)
        self.loading.rush_files_chosen.connect(self.add_rush_files)
        self.loading.loading_progressed.connect(self._on_loading_progressed)
        self.loading.rush_loaded.connect(self._on_rush_loaded)
        self.loading.load_failed.connect(self._on_load_failed)

    def _create_saved_blocks(self) -> None:
        """The saved rushes, once: read the files still there, show the missing ones as missing."""
        if self._waiting_saved_paths is None:
            return
        saved_paths = self._waiting_saved_paths
        self._waiting_saved_paths = None
        for saved_path in map(Path, saved_paths):
            block = self._add_block(saved_path)
            if saved_path.is_file():
                block.show_loading()
                self.loading.open_rush_file(saved_path)
            else:
                block.show_missing()
        self.dialog_linking.schedule()  # the saved transcripts have blocks now

    def _add_block(self, rush_path: Path) -> RushBlock:
        block = RushBlock(rush_path)
        block.remove_requested.connect(lambda: self.remove_block(block))
        block.playback_started.connect(lambda: self._pause_other_blocks(block))
        block.activated.connect(lambda: self._set_active_block(block))
        self.loading.watch_drops_on(block.waveform_view.viewport())
        self.transcripts.follow_block(block)
        self.voices.follow_block(block)
        block.transcript_panel.set_dialog_lines(self.dialog_linking.dialog_lines)
        block.transcript_panel.clips_rearranged.connect(self.dialog_linking.schedule)
        block.transcript_panel.split_takes.set_casting_getter(self.dialog_linking.get_casting)
        block.transcript_panel.script_line_requested.connect(self.script_line_requested)
        block.transcript_panel.speakers_changed.connect(lambda _speakers: self.refresh_completeness())
        block.characters_label.missing_dialogs_requested.connect(self.show_missing_dialogs)
        block.completeness_requested.connect(self.refresh_completeness)
        block.volume.set_gain(self._saved_gains.pop(str(rush_path), RushGain()))
        block.gain_changed.connect(self.rushes_changed)
        self.blocks_layout.insertWidget(len(self.blocks), block)  # before the stretch
        self.blocks.append(block)
        self._update_hint()
        return block

    def _set_dialog_lines(self, dialog_lines: tuple[DialogLine, ...]) -> None:
        """Kept at once; the rushes' marks are drawn again one per event-loop pass (typing never waits for them)."""
        for block in self.blocks:
            block.transcript_panel.set_dialog_lines(dialog_lines, is_drawn_later=True)
            self.marks_drawing.add(block, block.transcript_panel.draw_clip_marks)
        self.marks_drawing.add(self, self.dialog_lines_changed.emit)

    def _discard_block(self, block: RushBlock) -> None:
        self.marks_drawing.discard(block)
        block.release()
        self.loading.stop_watching(block.waveform_view.viewport())
        self.blocks.remove(block)
        if self._active_block is block:
            self._active_block = None
        self.blocks_layout.removeWidget(block)
        block.deleteLater()
        self._update_hint()

    def _update_hint(self) -> None:
        has_blocks = bool(self.blocks)
        self.hint_label.setVisible(not has_blocks)
        self.scroll_area.setVisible(has_blocks)

    def _set_active_block(self, block: RushBlock) -> None:
        self._active_block = block

    def _pause_other_blocks(self, playing_block: RushBlock) -> None:
        for block in self.blocks:
            if block is not playing_block:
                block.pause()

    def _on_loading_progressed(self, rush_path: Path, percent_read: int) -> None:
        block = self.find_block(rush_path)
        if block is not None:
            block.show_loading(percent_read)

    def _on_rush_loaded(self, audio_info: AudioFileInfo, waveform_peaks: WaveformPeaks) -> None:
        block = self.find_block(audio_info.file_path)
        if block is not None:
            block.show_rush(audio_info, waveform_peaks)
            self.transcripts.on_rush_loaded(block)
        self.preparation_changed.emit()

    def _on_load_failed(self, rush_path: Path) -> None:
        """The file could not be read (the user was told): its block goes away."""
        block = self.find_block(rush_path)
        if block is not None:
            self._discard_block(block)
            self.rushes_changed.emit()
        self.preparation_changed.emit()
