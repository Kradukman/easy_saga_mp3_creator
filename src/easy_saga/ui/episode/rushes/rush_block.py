"""One rush in the Rushes tab: an audio block (`ui/common/audio_block.py`: waveform, playback, controller, volume,
one plays at a time) with its name, its status, its characters, its saturations, its transcript, its voices, and a
button to remove it.

It is first shown loading (or missing, for a saved file that is gone), then with its waveform once the tab gives it
the read file. Its own hooks: the playhead also follows the transcript, a voice's clip plays alone, and the waveform's
right-click menu adds a transcript line for the selected passage.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QMenu, QStyle, QToolButton

from easy_saga.audio.audio_file_info import AudioFileInfo
from easy_saga.audio.saturation_detection import Saturation, find_next_saturation
from easy_saga.audio.time_code import format_time_code
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.core.episode.cycling import find_next_wrapping
from easy_saga.core.episode.rushes.dialog_takes import list_take_rows
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.ui.common.audio_block import AudioBlock
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.rush_characters_label import RushCharactersLabel
from easy_saga.ui.episode.rushes.rush_transcript_panel import RushTranscriptPanel
from easy_saga.ui.episode.rushes.rush_voices_panel import RushVoicesPanel

WAVEFORM_HEIGHT = 160
_LISTED_SATURATIONS = 20  # time codes in the tooltip of the saturation button


class RushBlock(AudioBlock):
    """A card for one audio file: loading, missing, or loaded (waveform + controller)."""

    remove_requested = Signal()
    gain_changed = Signal()  # the rush's volume changes were changed (to save)
    completeness_requested = Signal()  # Analyse completeness clicked (the tab measures it, from every rush)

    def __init__(self, rush_path: Path) -> None:
        super().__init__(WAVEFORM_HEIGHT)
        self.rush_path = rush_path
        self._audio_info: AudioFileInfo | None = None
        self._waveform_peaks: WaveformPeaks | None = None
        self._saturations: tuple[Saturation, ...] = ()
        self._loading_percent: int | None = None
        self._is_missing = False
        self._clip_end_seconds: float | None = None  # playing one clip only (a voice heard): stop there
        self._heard_clip_counts: dict[int, int] = {}  # per voice: how many of its clips were played
        self._build_widgets()
        self._build_layout()
        self.volume.gain_changed.connect(lambda _rush_gain, is_finished: is_finished and self.gain_changed.emit())
        self.transcript_panel.set_playhead_getter(self.playback.get_position_seconds)
        self.transcript_panel.speakers_changed.connect(self.characters_label.show_speakers)
        self.transcript_panel.display_changed.connect(self.refresh_voices)
        self.transcript_panel.add_below_status(self.voices_panel)
        self.voices_panel.outtakes_chosen.connect(self.transcript_panel.set_voice_as_outtakes)
        self.voices_panel.play_requested.connect(self._play_voice)
        self.voices_panel.character_requested.connect(self._go_to_next_clip_of_character)
        self.voices_panel.voices_merge_requested.connect(self.transcript_panel.merge_voices)
        self.voices_panel.voices_said_different.connect(self.transcript_panel.set_voices_different)
        self._connect_parts()
        self.retranslate()

    def get_audio_info(self) -> AudioFileInfo | None:
        """What the rush's header says (rate, length), or None before it is read."""
        return self._audio_info

    def get_waveform_peaks(self) -> WaveformPeaks | None:
        """The rush's peaks (the Characters tab draws its clips from them, without reading the file again)."""
        return self._waveform_peaks

    def show_loading(self, percent_read: int = 0) -> None:
        """Show how much of the rush is read."""
        self._loading_percent = percent_read
        self.retranslate()

    def show_missing(self) -> None:
        """The saved file is gone: say where it was; the user can remove the rush."""
        self._is_missing = True
        self.retranslate()

    def show_rush(self, audio_info: AudioFileInfo, waveform_peaks: WaveformPeaks) -> None:
        """The file was read: draw its waveform and get ready to play it."""
        self._audio_info = audio_info
        self._waveform_peaks = waveform_peaks
        self._saturations = waveform_peaks.saturations
        self._loading_percent = None
        self.show_audio(audio_info.file_path, waveform_peaks, audio_info.duration_seconds)
        self.retranslate()

    def _on_completeness_clicked(self) -> None:
        self.is_completeness_asked = True
        self.completeness_requested.emit()

    def refresh_voices(self) -> None:
        """The voices panel shows the transcript as it is now."""
        panel = self.transcript_panel
        self.voices_panel.show_voices(panel.get_shown_transcript(), panel.get_dialog_lines())

    def play_clip(self, start_seconds: float, end_seconds: float) -> None:
        """Play this passage only, from its start (the playhead stays at its end)."""
        if not self.is_loaded():
            return
        self.playback.seek(start_seconds)
        self.waveform_view.center_on(start_seconds)
        if not self.playback.is_playing():
            self.playback.toggle_play_pause()
        self._clip_end_seconds = end_seconds
        self.activated.emit()

    def retranslate(self) -> None:
        super().retranslate()
        self.remove_button.setToolTip(self.tr("Remove this rush (the file itself is kept)"))
        self.characters_label.retranslate()
        self.completeness_button.setText(self.tr("Analyse completeness"))
        self.completeness_button.setToolTip(
            self.tr("How much of each character of this rush is recorded in the episode, and what is missing")
        )
        self.status_label.setText(self._get_status_text())
        self.status_label.setVisible(bool(self.status_label.text()))
        self.saturation_button.setVisible(bool(self._saturations))
        if self._saturations:
            self.saturation_button.setText(self._get_saturation_count_text())
            self.saturation_button.setToolTip(self._get_saturation_list_text())

    def _get_status_text(self) -> str:
        if self._is_missing:
            return self.tr("Missing: {0}").format(str(self.rush_path))
        if self._loading_percent is not None:
            return self.tr("Loading… {0} %").format(self._loading_percent)
        if self._audio_info is not None:
            return self.tr("{0} kHz").format(f"{self._audio_info.sample_rate / 1000:g}")
        return ""

    def _get_saturation_count_text(self) -> str:
        saturation_count = len(self._saturations)
        if saturation_count == 1:
            return self.tr("1 saturation")
        return self.tr("{0} saturations").format(saturation_count)

    def _get_saturation_list_text(self) -> str:
        """The start time of each saturation (the first ones only when there are many)."""
        listed_times = [format_time_code(saturation.start_seconds) for saturation in self._saturations]
        tooltip_lines = [self.tr("Go to the next saturation (clipping). Saturated at:")]
        tooltip_lines += listed_times[:_LISTED_SATURATIONS]
        hidden_count = len(listed_times) - _LISTED_SATURATIONS
        if hidden_count > 0:
            tooltip_lines.append(self.tr("and {0} more").format(hidden_count))
        return "\n".join(tooltip_lines)

    def _build_widgets(self) -> None:
        self.file_name_label = QLabel(self.rush_path.name)
        self.file_name_label.setToolTip(str(self.rush_path))
        set_text_role(self.file_name_label, "section")
        self.status_label = QLabel()
        set_text_role(self.status_label, "muted")
        self.characters_label = RushCharactersLabel()
        self.completeness_button = QToolButton()
        self.completeness_button.setAutoRaise(True)
        self.completeness_button.setVisible(False)  # once the rush has characters (the tab decides)
        self.completeness_button.clicked.connect(self._on_completeness_clicked)
        self.is_completeness_asked = False  # the user clicked Analyse completeness on this rush
        self.saturation_button = QToolButton()
        self.saturation_button.setAutoRaise(True)
        set_text_role(self.saturation_button, "danger")
        self.remove_button = QToolButton()
        self.remove_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        self.remove_button.setAutoRaise(True)
        self.transcript_panel = RushTranscriptPanel()
        self.voices_panel = RushVoicesPanel()

    def _build_layout(self) -> None:
        for header_widget in (
            self.file_name_label,
            self.status_label,
            self.characters_label,
            self.completeness_button,
            self.saturation_button,
            self.volume_note_label,
        ):
            self.header_layout.addWidget(header_widget)
        self.header_layout.addStretch(1)
        self.header_layout.addWidget(self.remove_button)
        self.add_below(self.transcript_panel)

    def _connect_parts(self) -> None:
        self.remove_button.clicked.connect(self.remove_requested)
        self.saturation_button.clicked.connect(self._go_to_next_saturation)
        self.transcript_panel.transcript_view.segment_clicked.connect(self.go_to_time)

    def build_waveform_menu(self) -> QMenu:
        """The waveform's right-click menu: add a transcript line for the selected passage, reset the volume."""
        waveform_menu = QMenu(self)
        add_line_action = waveform_menu.addAction(self.tr("Add a transcript line"), self._add_transcript_line)
        can_add_line = self.waveform_view.get_selection() is not None and self.transcript_panel.can_add_line()
        add_line_action.setEnabled(self.is_loaded() and can_add_line)
        if not self.transcript_panel.can_add_line():
            add_line_action.setToolTip(self.tr("Not while the rush is transcribed"))
        elif self.waveform_view.get_selection() is None:
            add_line_action.setToolTip(self.tr("Select a passage first: drag on the waveform"))
        waveform_menu.addSeparator()
        self.volume.add_reset_entries(waveform_menu, self.waveform_view.get_selection())
        waveform_menu.setToolTipsVisible(True)
        return waveform_menu

    def _add_transcript_line(self) -> None:
        """A line for the selected passage, its text opened for typing."""
        selection = self.waveform_view.get_selection()
        if selection is None:
            return
        row = self.transcript_panel.add_line(*selection, self.rush_path)
        self.waveform_view.clear_selection()
        self.transcript_panel.transcript_view.edit_text(row)

    def _go_to_next_saturation(self) -> None:
        """Move the playhead (and the playback) to the next saturation; the zoom level stays."""
        next_saturation = find_next_saturation(self._saturations, self.playback.get_position_seconds())
        if next_saturation is not None:
            self.go_to_time(next_saturation.start_seconds)

    def _play_voice(self, voice: int) -> None:
        """▶ of a voice: its next clip, the longest first (each click another one, around again after the last)."""
        transcript = self.transcript_panel.get_transcript()
        if transcript is None:
            return
        clips = _list_clips_of_voice(transcript, voice)
        if not clips:
            return
        heard_count = self._heard_clip_counts.get(voice, 0)
        self._heard_clip_counts[voice] = heard_count + 1
        self.play_clip(*clips[heard_count % len(clips)])

    def _go_to_next_clip_of_character(self, voice: int, speaker: str) -> None:
        """A name clicked in a voice's row (as in Script's navigator): its next clip of that voice after the current
        row of the table, the first one after the last; the row is selected and the playhead goes there."""
        panel = self.transcript_panel
        transcript = panel.get_transcript()
        if transcript is None:
            return
        take_rows = list_take_rows(transcript, panel.get_dialog_lines(), speaker, voice)
        transcript_view = panel.transcript_view
        next_row = find_next_wrapping(take_rows, transcript_view.currentRow())
        if next_row is None:
            return
        transcript_view.select_row(next_row)
        self.go_to_time(transcript.segments[next_row].start_seconds)

    def on_position(self, seconds: float) -> None:
        """The playhead and the transcript's row follow the playback; a voice's clip played alone stops at its end."""
        if self._clip_end_seconds is not None and seconds >= self._clip_end_seconds:
            self._clip_end_seconds = None
            self.playback.pause()
            return
        super().on_position(seconds)
        self.transcript_panel.transcript_view.highlight_time(seconds)

    def on_playing_changed(self, is_playing: bool) -> None:
        if not is_playing:
            self._clip_end_seconds = None  # paused by the user: the next play goes on
        super().on_playing_changed(is_playing)


def _list_clips_of_voice(transcript: RushTranscript, voice: int) -> list[tuple[float, float]]:
    """The (start, end) of the voice's clips, the longest first (the clearest to recognise a voice)."""
    clips = [
        (segment.start_seconds, segment.end_seconds)
        for segment, clip_marks in zip(transcript.segments, transcript.clip_marks, strict=True)
        if clip_marks.voice == voice
    ]
    return sorted(clips, key=lambda clip: clip[0] - clip[1])
