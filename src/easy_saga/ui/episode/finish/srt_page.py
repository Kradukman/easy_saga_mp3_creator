"""Finish ▸ SRT Analysis: the finished episode's subtitles, found from its audio and the script, checked, saved.

From top to bottom: the player (waveform: a passage selected → right-click ▸ Add a subtitle for the selection); the
analysis (Analyse / Stop, where it is, a link to Tools ▸ Rush analysis… without the speech model); which kinds the
SRT holds; the rows to check (count, Next to check (F8), Check all); the table (`subtitle_table.py`, edited through
`subtitle_editor.py`); Save SRT / Export SRT…, enabled once every row the SRT holds is checked.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from easy_saga.audio.srt_file import write_srt
from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.finish.final_analysis import compute_final_signature
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.episode.finish.finish_script_items import list_finish_items
from easy_saga.core.episode.finish.heard_voices import HeardVoices
from easy_saga.core.episode.finish.subtitle_timing import build_srt_segments
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.ui.common.ai_models import get_text_embedder_maker, is_voice_model_downloaded
from easy_saga.ui.common.audio_block import install_arrows_to_jump
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.finish_settings import read_is_grouping_quick_lines, read_timing_rules
from easy_saga.ui.common.fixed_shortcuts import NEXT_TO_CHECK_SHORTCUT
from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.sound_models import are_sound_models_downloaded
from easy_saga.ui.common.subtitle_grouping_choices import SubtitleGroupingChoices
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.episode.finish.final_analysis_runner import AnalysisState, FinalAnalysisRunner
from easy_saga.ui.episode.finish.final_audio_player import FinalAudioPlayer
from easy_saga.ui.episode.finish.subtitle_editor import SubtitleEditor
from easy_saga.ui.episode.finish.subtitle_kind_choices import SubtitleKindChoices, read_shown_kinds
from easy_saga.ui.episode.finish.subtitle_table import SubtitleTable


class SrtPage(DockableArea):
    """Finish ▸ SRT Analysis: the finished episode's subtitles, found from its audio and the script, checked, saved."""

    transcript_changed = Signal(object)  # RushTranscript
    voices_changed = Signal(object)  # HeardVoices
    subtitles_changed = Signal(object)  # FinalSubtitles
    srt_path_changed = Signal(str)
    analysis_settings_requested = Signal()  # Tools ▸ Rush analysis… (the speech model)

    def __init__(self) -> None:
        super().__init__("finish.srt", has_title_bar=False)
        self._audio_path: Path | None = None
        self._script: AnalyzedScript | None = None
        self._transcript: RushTranscript | None = None
        self._voices: HeardVoices | None = None
        self.read_casting: Callable[[], dict[str, str]] = dict  # the actor of each character (set by the episode)
        self._current_signature = ""  # of the transcript and script as they are now ("" before both)
        self.srt_path = ""
        self.player = FinalAudioPlayer()
        self.table = SubtitleTable()
        self.editor = SubtitleEditor(self.table, self.player.read_playhead)
        self.runner = FinalAnalysisRunner(self)
        self.kind_choices = SubtitleKindChoices()
        self.grouping_choices = SubtitleGroupingChoices()
        self._build_controls()
        self._build_layout()
        self._connect_parts()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- What the section gives -------------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.grouping_choices.show_saved_choices()  # it may have changed in Settings ▸ Finish

    def set_audio_path(self, audio_path: Path | None) -> None:
        """Load the finished episode's audio in the player (cleared when there is none)."""
        self._audio_path = audio_path
        if audio_path is not None and audio_path.is_file():
            self.player.load(audio_path)
        else:
            self.player.clear()
        self.retranslate()

    def set_script(self, analyzed_script: AnalyzedScript) -> None:
        """Give the episode's analysed script: the lines the subtitles can come from."""
        self._script = analyzed_script
        self.editor.set_script_items(list_finish_items(analyzed_script))
        self._refresh_signature()
        self.retranslate()

    def show_saved(
        self,
        transcript: RushTranscript | None,
        subtitles: FinalSubtitles,
        srt_path: str,
        voices: HeardVoices | None = None,
    ) -> None:
        """Show what the episode saved: transcript, subtitles, SRT file, voices."""
        self._transcript, self.srt_path, self._voices = transcript, srt_path, voices
        self.editor.show_subtitles(subtitles)
        self._refresh_signature()
        self.retranslate()

    @property
    def subtitles(self) -> FinalSubtitles:
        """The subtitles shown."""
        return self.editor.subtitles

    @property
    def transcript(self) -> RushTranscript | None:
        """The finished episode's transcript, or None before the analysis."""
        return self._transcript

    @property
    def voices(self) -> HeardVoices | None:
        """The voices heard in the finished episode, or None before the analysis."""
        return self._voices

    # ----- Analysis ------------------------------------------------------------------------

    def start_analysis(self) -> None:
        """Analyse the finished episode (needs its audio and the script)."""
        if self._audio_path is not None and self._script is not None:
            self.runner.start(
                self._audio_path,
                self._script,
                self._transcript,
                self.editor.subtitles,
                self._voices,
                self.read_casting(),
            )

    def _on_transcript_ready(self, transcript: RushTranscript) -> None:
        self._transcript = transcript
        self._refresh_signature()
        self.transcript_changed.emit(transcript)

    def _on_voices_ready(self, voices: HeardVoices) -> None:
        self._voices = voices
        self._refresh_signature()
        self.voices_changed.emit(voices)

    def _on_subtitles_ready(self, subtitles: FinalSubtitles) -> None:
        self.editor.show_subtitles(subtitles)
        self.subtitles_changed.emit(subtitles)
        self.retranslate()

    def _refresh_signature(self) -> None:
        """What an analysis now would be computed from (the script was typed, the episode transcribed…)."""
        if self._transcript is None or self._script is None:
            self._current_signature = ""
            return
        voices_model_key = self._voices.model_key if self._voices is not None else ""
        is_meaning_used = get_text_embedder_maker() is not None
        self._current_signature = compute_final_signature(
            self._transcript, self._script, are_sound_models_downloaded(), voices_model_key, is_meaning_used
        )

    def _is_analysis_outdated(self) -> bool:
        """Analysed, but from another script, file or rules: the status proposes to analyse again."""
        has_rows = bool(self.editor.subtitles.rows)
        return has_rows and bool(self._current_signature) and self._current_signature != self.editor.subtitles.signature

    # ----- Checks and saving ------------------------------------------------------------------

    def go_to_next_to_check(self) -> None:
        """The next row to check after the chosen one (from the top after the last)."""
        to_check = self.editor.subtitles.list_rows_to_check(read_shown_kinds())
        if not to_check:
            return
        chosen_index = self.table.chosen_row.index if self.table.chosen_row is not None else -1
        next_index = next((row_index for row_index in to_check if row_index > chosen_index), to_check[0])
        self.table.select_index(next_index)
        self.player.go_to_time(self.editor.subtitles.rows[next_index].start_seconds)
        self.table.view.setFocus()

    def check_all(self) -> None:
        """Mark every row checked, after asking when some were not checked yet."""
        to_check_count = len(self.editor.subtitles.list_rows_to_check(read_shown_kinds()))
        if to_check_count:
            answer = QMessageBox.question(
                self,
                self.tr("Check all"),
                self.tr("{0} rows were not checked yet. Check them all?").format(to_check_count),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.editor.check_all()

    def save_srt(self) -> None:
        """Write the SRT where it was saved last (else ask where)."""
        if not self.srt_path:
            self.export_srt()
            return
        self._write_srt(Path(self.srt_path))

    def export_srt(self) -> None:
        """Ask where, then write the SRT (next to the audio, named after it, at first)."""
        default_path = self.srt_path or (str(self._audio_path.with_suffix(".srt")) if self._audio_path else "")
        chosen_path, _filter = QFileDialog.getSaveFileName(
            self, self.tr("Export the subtitles"), default_path, self.tr("Subtitles (*.srt)")
        )
        if chosen_path:
            self._write_srt(Path(chosen_path))

    def _write_srt(self, srt_path: Path) -> None:
        segments = build_srt_segments(
            self.editor.subtitles.rows, read_shown_kinds(), read_timing_rules(), read_is_grouping_quick_lines()
        )
        try:
            write_text_atomically(srt_path, write_srt(segments))
        except OSError as error:
            self.save_status_label.setText(self.tr("The SRT could not be written: {0}").format(error))
            return
        if str(srt_path) != self.srt_path:
            self.srt_path = str(srt_path)
            self.srt_path_changed.emit(self.srt_path)
        self.save_status_label.setText(self.tr("{0} subtitles saved in {1}.").format(len(segments), srt_path.name))

    # ----- Building -----------------------------------------------------------------------------

    def _build_controls(self) -> None:
        self.status_label = build_hint_label()
        self.status_label.setTextFormat(Qt.TextFormat.RichText)
        self.status_label.linkActivated.connect(lambda _link: self.analysis_settings_requested.emit())
        self.models_note_label = build_hint_label()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.analyse_button, self.stop_button = QPushButton(), QPushButton()
        self.to_check_label = QLabel()
        self.next_button, self.check_all_button = QPushButton(), QPushButton()
        self.save_button, self.export_button = QPushButton(), QPushButton()
        self.save_status_label = build_hint_label()
        next_shortcut = QShortcut(QKeySequence(NEXT_TO_CHECK_SHORTCUT), self)
        next_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        next_shortcut.activated.connect(self.go_to_next_to_check)
        install_arrows_to_jump(self)  # the finished episode's player (Space checks the table's rows here)
        self.player.link_area(self.table)  # the subtitles selected: the arrows move in their audio

    def _build_layout(self) -> None:
        """Rows that wrap when the page is narrow (`FlowLayout`): no row sets the window's smallest width."""
        page_layout = QVBoxLayout(self.area_body)
        apply_page_margins(page_layout)
        page_layout.addWidget(self.player)
        page_layout.addWidget(self.status_label)
        page_layout.addWidget(self.models_note_label)
        page_layout.addWidget(_build_flow_row(self.progress_bar, self.analyse_button, self.stop_button))
        page_layout.addWidget(
            _build_flow_row(self.kind_choices, self.to_check_label, self.next_button, self.check_all_button)
        )
        page_layout.addWidget(self.grouping_choices)  # a form taller than a row: on its own line
        page_layout.addWidget(self.table, stretch=1)
        page_layout.addWidget(self.save_status_label)
        page_layout.addWidget(_build_flow_row(self.save_button, self.export_button))

    def _connect_parts(self) -> None:
        self.analyse_button.clicked.connect(self.start_analysis)
        self.stop_button.clicked.connect(self.runner.stop)
        self.runner.state_changed.connect(lambda _state: self.retranslate())
        self.runner.progressed.connect(self.progress_bar.setValue)
        self.runner.transcript_ready.connect(self._on_transcript_ready)
        self.runner.voices_ready.connect(self._on_voices_ready)
        self.runner.subtitles_ready.connect(self._on_subtitles_ready)
        self.runner.failed.connect(lambda message: self.status_label.setText(self.tr("Failed: {0}").format(message)))
        self.editor.subtitles_changed.connect(self.subtitles_changed)
        self.editor.subtitles_changed.connect(lambda _subtitles: self.retranslate())
        self.kind_choices.kinds_changed.connect(lambda _kinds: self.retranslate())
        self.table.seek_requested.connect(self.player.go_to_time)
        self.player.position_changed.connect(self.table.highlight_time)
        self.player.subtitle_requested.connect(self.editor.add_row)
        self.next_button.clicked.connect(self.go_to_next_to_check)
        self.check_all_button.clicked.connect(self.check_all)
        self.save_button.clicked.connect(self.save_srt)
        self.export_button.clicked.connect(self.export_srt)

    # ----- Texts --------------------------------------------------------------------------------

    def retranslate(self) -> None:
        self.table.setAccessibleName(self.tr("Subtitles"))
        self.progress_bar.setAccessibleName(self.tr("Analysis progress"))
        self.analyse_button.setText(self.tr("Analyse again") if self.editor.subtitles.rows else self.tr("Analyse"))
        self.analyse_button.setToolTip(
            self.tr("Speech to text of the finished episode, then its dialogs and sounds found in the script "
                    "(your edits and checks are kept)")
        )  # fmt: skip
        self.stop_button.setText(self.tr("Stop"))
        is_running = self.runner.is_running()
        self.analyse_button.setEnabled(not is_running and self._audio_path is not None and self._script is not None)
        self.stop_button.setVisible(is_running)
        self.progress_bar.setVisible(is_running)
        self.status_label.setText(self._describe_state())
        self.models_note_label.setText(self._describe_missing_models())
        self.models_note_label.setVisible(bool(self.models_note_label.text()))
        self._retranslate_checks()

    def _retranslate_checks(self) -> None:
        shown_kinds = read_shown_kinds()
        to_check_count = len(self.editor.subtitles.list_rows_to_check(shown_kinds))
        has_rows = bool(self.editor.subtitles.rows)
        self.to_check_label.setText(self.tr("{0} rows to check").format(to_check_count) if has_rows else "")
        self.next_button.setText(self.tr("Next to check"))
        self.next_button.setToolTip(self.tr("The next row the analysis was not sure of (F8)"))
        self.next_button.setEnabled(to_check_count > 0)
        self.check_all_button.setText(self.tr("Check all"))
        self.check_all_button.setEnabled(to_check_count > 0)
        is_validated = has_rows and self.editor.subtitles.is_validated(shown_kinds)
        self.save_button.setText(self.tr("Save SRT"))
        self.export_button.setText(self.tr("Export SRT…"))
        for button in (self.save_button, self.export_button):
            button.setEnabled(is_validated)
            button.setToolTip("" if is_validated else self.tr("Check every row of the SRT first ({0} left)").format(
                to_check_count))  # fmt: skip
        self.save_button.setToolTip(self.srt_path if is_validated else self.save_button.toolTip())

    def _describe_state(self) -> str:
        state = self.runner.state
        if self._audio_path is None:
            return self.tr("Choose the finished episode's audio file above.")
        texts = {
            AnalysisState.NO_SPEECH_MODEL: self.tr(
                'The speech-to-text model is not downloaded: <a href="tools">Tools ▸ Rush analysis…</a>'
            ),
            AnalysisState.WAITING: self.tr("Waiting: another file is being transcribed."),
            AnalysisState.TRANSCRIBING: self.tr("Speech to text of the episode…"),
            AnalysisState.VOICES: self.tr("Finding who speaks each line (their voices)…"),
            AnalysisState.ANALYSING: self.tr("Finding the dialogs and listening for the sounds…"),
            AnalysisState.STOPPED: self.tr("Stopped."),
        }
        if state in texts:
            return texts[state]
        if not self.editor.subtitles.rows:
            return self.tr("Not analysed yet: Analyse finds the subtitles (it can take a while).")
        if self._is_analysis_outdated():
            return self.tr("The script or the audio changed since the analysis: Analyse again (your edits are kept).")
        return self.tr("{0} subtitles.").format(len(self.editor.subtitles.rows))

    def _describe_missing_models(self) -> str:
        """What the analysis does without a model, once there are subtitles: each in its own sentence."""
        if not self.editor.subtitles.rows:
            return ""
        notes = []
        if not are_sound_models_downloaded():
            notes.append(
                self.tr("Sounds are guessed: download the sound models (Tools ▸ Sound analysis…) to find them.")
            )
        if not is_voice_model_downloaded():
            notes.append(
                self.tr(
                    "Lines not in the script have no character: download the voice model (Tools ▸ Rush analysis…) "
                    "to know who speaks them."
                )
            )
        return "\n".join(notes)


def _build_flow_row(*widgets: QWidget) -> QWidget:
    """The widgets on one line, wrapping onto the next when the page is narrow."""
    row = QWidget()
    row_layout = FlowLayout(row, spacing.SPACING_M, spacing.SPACING_XS)
    for widget in widgets:
        row_layout.addWidget(widget)
    return row
