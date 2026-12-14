"""The speech-to-text part of a rush's block: its state, one action button, and the transcript lines.

Nothing runs unless asked: a rush waits (not started) until its Analyse button is clicked, or is analysed on its own
when "Analyse new rushes automatically" is on. States: not started (Analyse; "Analyse again" when its audio file
changed since its transcript), the model is needed (a link to Tools > Rush analysis…, Analyse disabled), waiting
for another rush, transcribing (Cancel), cancelled or failed (Analyse), done (the language and the number of lines).
The tab decides; the panel shows. The user's edits of the lines (text, kind of take, linked dialog) are made here.
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.text_folding import slice_words
from easy_saga.core.episode.rushes.dialog_coverage import (
    DialogCoverage,
    is_played_by_another_actor,
    measure_dialog_coverage,
)
from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings, measure_similarity
from easy_saga.core.episode.rushes.dialog_takes import count_takes_by_character
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    build_rush_transcript,
    is_outtake,
    list_voices,
    resolve_clip_link,
    with_added_segment,
    with_clip_kind,
    with_clip_linked,
    with_clip_unlinked,
    with_clip_voice,
    with_clip_voices,
    with_segment_split,
    with_segment_text,
    with_segments_joined,
    with_voice_as_outtakes,
    with_voices_merged,
    with_voices_said_different,
    without_segment,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.ai_models import get_matching_settings
from easy_saga.ui.common.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.take_kind_presentation import format_dialog_label
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.episode.rushes.analysis_status_bar import AnalysisStatusBar
from easy_saga.ui.episode.rushes.rush_split_takes import RushSplitTakes
from easy_saga.ui.episode.rushes.rush_transcript_view import RushTranscriptView

MODEL_NEEDED, WAITING, TRANSCRIBING, STOPPED, DONE = "model_needed", "waiting", "transcribing", "stopped", "done"
NOT_STARTED = "not_started"  # not analysed (or its file changed): Analyse starts it


class RushTranscriptPanel(QWidget):
    """Shows where the transcript of a rush stands; its button asks the tab to act."""

    speech_settings_requested = Signal()  # the link to Tools > Rush analysis… (to download the model)
    transcribe_requested = Signal()
    cancel_requested = Signal()
    transcript_edited = Signal()  # the user added, corrected or deleted a line (the project saves it)
    clips_rearranged = Signal()  # clips joined, split or given voices (the linking runs again)
    speakers_changed = Signal(list)  # [(character, number of takes)]: the characters detected in the rush
    script_line_requested = Signal(int)  # the analysis line of a clip's dialog: show it in the script
    display_changed = Signal()  # the state or the clips shown changed (the voices panel follows)

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self._percent_done: int | None = None  # None: the model loads, no progress known yet
        self._error_message = ""
        self._transcript: RushTranscript | None = None
        self._dialog_lines_by_index: dict[int, DialogLine] = {}
        self._matching_settings = MatchingSettings()  # the user's, read at each drawing of the marks
        self.status_bar = AnalysisStatusBar()
        self.status_bar.settings_requested.connect(self.speech_settings_requested)
        self.status_bar.action_clicked.connect(self._on_action_clicked)
        self.status_label = self.status_bar.status_label
        self.action_button = self.status_bar.action_button
        self.progress_bar = self.status_bar.progress_bar
        self.transcript_view = RushTranscriptView()
        self.split_takes = RushSplitTakes(self)
        self.transcript_view.text_edited.connect(self.change_line_text)
        self.transcript_view.delete_requested.connect(self.delete_line)
        self.transcript_view.kind_chosen.connect(self.set_kind)
        self.transcript_view.link_requested.connect(self._choose_dialog)
        self.transcript_view.unlink_requested.connect(self.unlink)
        self.transcript_view.join_requested.connect(self.join_with_next)
        self.transcript_view.split_requested.connect(self.split_at_playhead)
        self.transcript_view.voice_chosen.connect(self.set_voice)
        self.transcript_view.dialog_open_requested.connect(self._open_dialog_in_script)
        self.transcript_view.set_split_checker(self._is_playhead_inside)
        self._get_playhead_seconds: Callable[[], float] = lambda: 0.0
        self._build_layout()
        self._show_state("")
        follow_changes(self, on_language_change=self.retranslate)

    def get_transcript(self) -> RushTranscript | None:
        """The rush's transcript, or None before the analysis."""
        return self._transcript

    def show_transcript(self, transcript: RushTranscript) -> None:
        """Show the transcript and its clips' marks."""
        self._transcript = transcript
        self.transcript_view.set_segments(transcript.segments)
        self._show_clip_marks()
        self._show_state(DONE)

    def set_dialog_lines(self, dialog_lines: tuple[DialogLine, ...], is_drawn_later: bool = False) -> None:
        """The script's dialogs (to show the linked ones, to choose one); `is_drawn_later`: by `draw_clip_marks`."""
        self._dialog_lines_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
        if not is_drawn_later:
            self.draw_clip_marks()

    def draw_clip_marks(self) -> None:
        """Draw the clips' kinds, dialogs and voices again (once transcribed)."""
        if self.state == DONE:
            self._show_clip_marks()

    def get_dialog_lines(self) -> tuple[DialogLine, ...]:
        """The script's dialogs the clips are linked to."""
        return tuple(self._dialog_lines_by_index.values())

    def get_shown_transcript(self) -> RushTranscript | None:
        """The transcript, when it is the one shown (not while the rush is transcribed again or waits to be)."""
        return self._transcript if self.state == DONE else None

    def add_below_status(self, widget: QWidget) -> None:
        """A part shown between the status and the lines (the voices)."""
        panel_layout = self.layout()
        panel_layout.insertWidget(panel_layout.indexOf(self.status_bar) + 1, widget)

    def set_found_voices(self, segments: tuple[SubtitleSegment, ...], voices: tuple[int, ...]) -> None:
        """The voices found for these clips; dropped if the clips were edited meanwhile."""
        if self._transcript is None or self._transcript.segments != segments:
            return
        self._rearrange(with_clip_voices(self._transcript, voices))

    def set_voice_as_outtakes(self, voice: int, is_outtake_voice: bool) -> None:
        """The user says a voice is not playing in this rush (its clips are outtakes), or plays again."""
        if self._transcript is None:
            return
        self._edit_marks(lambda transcript: with_voice_as_outtakes(transcript, voice, is_outtake_voice))
        self.clips_rearranged.emit()

    def set_voice(self, row: int, voice: int) -> None:
        """The user puts clip `row` in another voice (it was grouped wrong); the linking runs again."""
        if self._transcript is None or self._transcript.clip_marks[row].voice == voice:
            return
        self._edit_marks(lambda transcript: with_clip_voice(transcript, row, voice))
        self.clips_rearranged.emit()

    def merge_voices(self, merged_voice: int, kept_voice: int) -> None:
        """The two voices are one person: one voice now (the linking runs again)."""
        if self._transcript is None:
            return
        self._edit_marks(lambda transcript: with_voices_merged(transcript, merged_voice, kept_voice))
        self.clips_rearranged.emit()

    def set_voices_different(self, first_voice: int, second_voice: int) -> None:
        """The two voices are two people: the pair is not proposed again."""
        self._edit_marks(lambda transcript: with_voices_said_different(transcript, first_voice, second_voice))

    def set_kind(self, row: int, take_kind: TakeKind | None) -> None:
        """The user's kind for clip `row` (the automatic linking keeps it). A clip set aside (Outtake, Blooper) or
        brought back as a take: the linking runs again (unlinks it, or links it)."""
        if self._transcript is None:
            return
        was_outtake = is_outtake(self._transcript, row)
        self._edit_marks(lambda transcript: with_clip_kind(transcript, row, take_kind))
        if is_outtake(self._transcript, row) != was_outtake:
            self.clips_rearranged.emit()

    def link_to(self, row: int, dialog_line: DialogLine) -> None:
        """The user links clip `row` to this dialog (the automatic linking keeps it)."""
        clip_link = ClipLink(dialog_line.line_index, dialog_line.text)
        self._edit_marks(lambda transcript: with_clip_linked(transcript, row, clip_link))

    def unlink(self, row: int) -> None:
        """Clip `row` is a take of no dialog (and stays so: the automatic linking does not link it again)."""
        self._edit_marks(lambda transcript: with_clip_unlinked(transcript, row))

    def set_playhead_getter(self, get_playhead_seconds: Callable[[], float]) -> None:
        """Where the rush's playhead is ("Split at the playhead")."""
        self._get_playhead_seconds = get_playhead_seconds

    def join_with_next(self, row: int) -> None:
        """Clip `row` and the next one are one dialog: one clip, linked at once between its neighbours' dialogs."""
        if self._transcript is None or row + 1 >= len(self._transcript.segments):
            return
        joined_transcript = with_segments_joined(self._transcript, row, row + 1)
        self._rearrange(self.split_takes.link_new_clips(joined_transcript, (row,), self.get_dialog_lines()), False)

    def split_at_playhead(self, row: int) -> None:
        """Clip `row` cut in two at the playhead (the linking keeps the parts apart); each part linked at once."""
        if self._transcript is not None and self._is_playhead_inside(row):
            split_transcript = with_segment_split(self._transcript, row, round(self._get_playhead_seconds(), 3))
            new_rows = (row, row + 1)
            self._rearrange(self.split_takes.link_new_clips(split_transcript, new_rows, self.get_dialog_lines()), False)

    def _is_playhead_inside(self, row: int) -> bool:
        if self._transcript is None:
            return False
        segment = self._transcript.segments[row]
        return segment.start_seconds < self._get_playhead_seconds() < segment.end_seconds

    def _rearrange(self, rearranged_transcript: RushTranscript, is_linking_needed: bool = True) -> None:
        """Show the new clips; the whole linking runs again unless they were linked already (`link_new_clips`)."""
        self._transcript = rearranged_transcript
        self.show_transcript(rearranged_transcript)
        self.transcript_edited.emit()
        if is_linking_needed:
            self.clips_rearranged.emit()

    def can_add_line(self) -> bool:
        """Not while the rush is (about to be) transcribed: its new transcript would replace the line."""
        return self.state not in (WAITING, TRANSCRIBING)

    def add_line(self, start_seconds: float, end_seconds: float, rush_path: Path) -> int:
        """A hand-made line with empty text, in time order (it starts a transcript if there is none); its row."""
        transcript = self._transcript or build_rush_transcript(rush_path, "", ())
        self._transcript, row = with_added_segment(transcript, SubtitleSegment(start_seconds, end_seconds, ""))
        self.show_transcript(self._transcript)
        self.transcript_edited.emit()
        return row

    def change_line_text(self, row: int, text: str) -> None:
        """A corrected text; a line written by hand (it had none) is linked at once between its neighbours'."""
        if self._transcript is None or self._transcript.segments[row].text == text:
            return
        is_new_clip = not self._transcript.segments[row].text.strip()
        self._transcript = with_segment_text(self._transcript, row, text)
        if is_new_clip:
            self._transcript = self.split_takes.link_new_clips(self._transcript, (row,), self.get_dialog_lines())
            self._show_clip_marks()
        self.transcript_edited.emit()

    def delete_line(self, row: int) -> None:
        """Delete a line of the transcript; `transcript_edited`."""
        if self._transcript is None:
            return
        self._transcript = without_segment(self._transcript, row)
        self.show_transcript(self._transcript)
        self.transcript_edited.emit()

    def _edit_marks(self, edit_transcript: Callable[[RushTranscript], RushTranscript]) -> None:
        if self._transcript is None:
            return
        self._transcript = edit_transcript(self._transcript)
        self._show_clip_marks()
        self.transcript_edited.emit()

    def _choose_dialog(self, row: int) -> None:
        """Right-click ▸ Link to a dialog…: the picker opens on the dialog closest to the clip's words."""
        if self._transcript is None or not self._dialog_lines_by_index:
            return
        dialog_picker = DialogPickerDialog(
            tuple(self._dialog_lines_by_index.values()), self._transcript.segments[row].text, self
        )
        if dialog_picker.exec() and (chosen_dialog := dialog_picker.get_chosen_dialog()) is not None:
            self.link_to(row, chosen_dialog)
        dialog_picker.deleteLater()

    def _show_clip_marks(self) -> None:
        if self._transcript is None:
            return
        dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in self._dialog_lines_by_index.items()}
        dialog_lines = tuple(self._dialog_lines_by_index.values())
        self.speakers_changed.emit(count_takes_by_character(self._transcript, dialog_lines))
        self.transcript_view.set_voices(list_voices(self._transcript), self._transcript.outtake_voices)
        coverages = measure_dialog_coverage(self._transcript, dialog_lines)
        self._matching_settings = get_matching_settings()  # read once for all the clips: slow to read
        for row, clip_marks in enumerate(self._transcript.clip_marks):
            self.transcript_view.set_row_marks(
                row,
                clip_marks.kind,
                is_kind_automatic=not clip_marks.is_kind_set_by_user,
                dialog_label=self._get_dialog_label(clip_marks, dialog_texts),
                is_link_automatic=not clip_marks.is_link_set_by_user,
                voice=clip_marks.voice,
                is_outtake=is_outtake(self._transcript, row),
                kind_reason=self._describe_kind(row, clip_marks, dialog_texts, coverages),
            )
        self.transcript_view.set_split_takes(self.split_takes.describe_split_takes(self._transcript, dialog_lines))
        self.display_changed.emit()

    def _open_dialog_in_script(self, row: int) -> None:
        """A double-click on a clip's dialog: where that dialog is in the script now."""
        clip_link = self._transcript.clip_marks[row].link if self._transcript is not None else None
        if clip_link is None:
            return
        dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in self._dialog_lines_by_index.items()}
        line_index = resolve_clip_link(clip_link, dialog_texts)
        if line_index is not None:
            self.script_line_requested.emit(line_index)

    def _describe_kind(
        self, row: int, clip_marks: ClipMarks, dialog_texts: dict[int, str], coverages: dict[tuple, DialogCoverage]
    ) -> str:
        """The Kind cell's tooltip: why the kind was found, and how alike the clip and its dialog are."""
        kind_reason = self._get_kind_reason(clip_marks, dialog_texts, coverages)
        similarity_note = self._get_similarity_note(row, clip_marks, dialog_texts)
        return "\n".join(note for note in (kind_reason, similarity_note) if note)

    def _get_similarity_note(self, row: int, clip_marks: ClipMarks, dialog_texts: dict[int, str]) -> str:
        """ "Similarity to its dialog: N %" for a take or an improvisation: what tells one from the other."""
        if clip_marks.link is None or clip_marks.kind not in (TakeKind.GOOD, TakeKind.BAD, TakeKind.IMPROVISATION):
            return ""
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is None:
            return ""
        clip_text = self._transcript.segments[row].text
        if clip_marks.link.part is not None:  # a part: how alike it is to the words of its part
            part_text = slice_words(dialog_texts[line_index], *clip_marks.link.part)
            similarity = measure_similarity(clip_text, part_text, self._matching_settings)
            return self.tr("Similarity to its part of the dialog: {0} %").format(round(similarity * 100))
        similarity = measure_similarity(clip_text, dialog_texts[line_index], self._matching_settings)
        return self.tr("Similarity to its dialog: {0} %").format(round(similarity * 100))

    def _get_kind_reason(
        self, clip_marks: ClipMarks, dialog_texts: dict[int, str], coverages: dict[tuple, DialogCoverage]
    ) -> str:
        """Why the linking chose an automatic kind (an outtake: its character is barely covered by its voice here)."""
        if clip_marks.is_kind_set_by_user:
            return ""
        if clip_marks.kind == TakeKind.IMPROVISATION:
            return self.tr("Said among the takes of this dialog, in other words: probably an improvisation")
        if clip_marks.kind == TakeKind.NOT_A_TAKE:
            return self.tr("Not a take: no dialog of the script, and not said among the takes (talk, a pause, …)")
        if clip_marks.kind != TakeKind.OUTTAKE or clip_marks.link is None:
            return ""
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is None:
            return ""
        speaker = self._dialog_lines_by_index[line_index].speaker
        coverage = coverages.get((clip_marks.voice, speaker))
        if coverage is None:
            return ""
        casting = self.split_takes.get_casting()
        if is_played_by_another_actor(coverages, clip_marks.voice, speaker, casting):
            return self.tr(
                "Probably not a dialog of {0}: {0} is played by another actor (another kind keeps it)"
            ).format(speaker)
        return self.tr(
            "Probably not a dialog of {0}: only {1} of their {2} dialogs in this rush (another kind keeps it)"
        ).format(speaker, coverage.covered, coverage.total)

    def _get_dialog_label(self, clip_marks: ClipMarks, dialog_texts: dict[int, str]) -> str:
        """The clip's dialog; for a good take of a part, the part (an attempt shows the dialog it tried)."""
        clip_link = clip_marks.link
        if clip_link is None:
            return ""
        if not dialog_texts:  # the script is not known yet
            return clip_link.line_text
        line_index = resolve_clip_link(clip_link, dialog_texts)
        if line_index is None:
            return self.tr("(dialog not in the script any more) {0}").format(clip_link.line_text)
        part = clip_link.part if clip_marks.kind == TakeKind.GOOD else None
        return format_dialog_label(self._dialog_lines_by_index[line_index], part)

    def show_model_needed(self) -> None:
        """The chosen speech model is not downloaded: nothing can run until it is (Transcribe is disabled)."""
        self._show_state(MODEL_NEEDED)

    def show_not_started(self) -> None:
        """Not transcribed yet: the automatic analysis is off (Tools > Rush analysis…), Transcribe starts it."""
        self._show_state(NOT_STARTED)

    def show_waiting(self) -> None:
        """Show that the analysis waits its turn."""
        self._show_state(WAITING)

    def show_transcribing(self, percent_done: int | None) -> None:
        """`percent_done` None: the model loads and the first words are looked for (the bar is busy)."""
        if self.state != TRANSCRIBING:
            self.transcript_view.set_segments(())  # a new transcription starts from nothing
        self._percent_done = percent_done
        self.status_bar.show_progress(percent_done)
        self._show_state(TRANSCRIBING)

    def append_segment(self, segment: SubtitleSegment) -> None:
        """Show one more line, while the speech to text runs."""
        self.transcript_view.add_segment(segment)

    def show_stopped(self, error_message: str = "") -> None:
        """Cancelled ("") or failed: the lines found so far are dropped, Transcribe starts again."""
        self._error_message = error_message
        self.transcript_view.set_segments(self._transcript.segments if self._transcript else ())
        self._show_state(STOPPED)

    def retranslate(self) -> None:
        analyse_tooltip = ""
        if self.state in (MODEL_NEEDED, STOPPED, NOT_STARTED):
            analyse_tooltip = self.tr("Transcribe the rush, then find its voices")
            if self._transcript is not None:
                analyse_tooltip += "\n" + self.tr("Its lines, hand-made ones too, are replaced")
        self.status_bar.show_status(
            self._get_status_text(), self._get_action_text(), analyse_tooltip, can_act=self.state != MODEL_NEEDED
        )

    def _show_state(self, state: str) -> None:
        self.state = state
        self.setVisible(bool(state))
        has_lines = self.transcript_view.rowCount() > 0
        self.transcript_view.setVisible(has_lines or state == TRANSCRIBING)
        self.status_bar.set_progress_visible(state == TRANSCRIBING)
        self.retranslate()
        self.display_changed.emit()

    def _get_status_text(self) -> str:
        if self.state == MODEL_NEEDED:
            return self.tr('Speech model not downloaded: <a href="speech">Tools ▸ Rush analysis…</a>')
        if self.state == NOT_STARTED and self._transcript is not None:
            return self.tr("The audio file changed since it was transcribed")
        if self.state == NOT_STARTED:
            return self.tr("Not analysed yet")
        if self.state == WAITING:
            return self.tr("Waiting to transcribe (another rush is being transcribed)")
        if self.state == TRANSCRIBING and self._percent_done is None:
            return self.tr("Loading the speech model…")
        if self.state == TRANSCRIBING:
            return self.tr("Transcribing… {0} %").format(self._percent_done)
        if self.state == STOPPED:
            if self._error_message:
                return self.tr("Transcription failed: {0}").format(self._error_message)
            return self.tr("Transcription cancelled")
        if self.state == DONE and self._transcript is not None:
            line_count = len(self._transcript.segments)
            if not self._transcript.language:  # only hand-made lines
                return self.tr("Transcript: {0} lines").format(line_count)
            return self.tr("Transcript ({0}): {1} lines").format(self._transcript.language, line_count)
        return ""

    def _get_action_text(self) -> str:
        if self.state in (WAITING, TRANSCRIBING):
            return self.tr("Cancel")
        if self.state == NOT_STARTED and self._transcript is not None:
            return self.tr("Analyse again")
        if self.state in (MODEL_NEEDED, STOPPED, NOT_STARTED):
            return self.tr("Analyse")
        return ""

    def _on_action_clicked(self) -> None:
        if self.state in (STOPPED, NOT_STARTED):
            self.transcribe_requested.emit()
        else:
            self.cancel_requested.emit()

    def _build_layout(self) -> None:
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(SPACING_S)
        panel_layout.addWidget(self.status_bar)
        panel_layout.addWidget(self.transcript_view)
