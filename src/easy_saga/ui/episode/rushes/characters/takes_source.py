"""The takes of the script's dialogs, for the area of the chosen lines: one clip block per take, in recording order;
under a dialog alone, the clips close to it that are not its takes ("Possible takes", open, when it has none).

It reads the Rushes tab's transcripts, again when they change. An edit goes through `ClipEditing`, so it is shown in the
Rushes tab too, and saved.
"""

from pathlib import Path
from weakref import WeakSet

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QVBoxLayout, QWidget
from shiboken6 import isValid

from easy_saga.core.episode.rushes.dialog_matching import measure_similarity
from easy_saga.core.episode.rushes.dialog_takes import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.new_clip_linking import SplitTake, find_split_takes, list_possible_takes
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.ai_models import get_matching_settings
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.episode_selection import ScriptSoundLine
from easy_saga.ui.common.line_sounds.line_section import LineSection
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource, SectionPart
from easy_saga.ui.common.take_kind_presentation import format_dialog_label
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipRow, SimilarClipsTable
from easy_saga.ui.episode.rushes.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.clip_editing import ClipEditing
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab


class TakesSource(LineSoundsSource):
    """The takes of the script's dialogs, for the area of the chosen lines: one clip block per take."""

    def __init__(self, rushes_tab: RushesTab, dialog_parent: QWidget) -> None:
        super().__init__(dialog_parent)
        self._rushes_tab = rushes_tab
        self._is_stale = True
        self._dialog_lines: tuple[DialogLine, ...] = ()
        self._takes_by_dialog: dict[int, list[ClipPlace]] = {}
        self._clips_by_dialog: dict[int, list[ClipPlace]] = {}
        # The split takes of each rush, for the transcripts they were found in (found again when those change).
        self._split_takes_found_in: tuple[RushTranscript, ...] = ()
        self._split_takes_by_path: dict[str, list[SplitTake]] = {}
        self._blocks: WeakSet[ClipBlock] = WeakSet()
        self.clip_editing = ClipEditing(rushes_tab, dialog_parent, self._list_blocks)
        self.clip_editing.clips_changed.connect(self.reload)
        rushes_tab.rushes_changed.connect(self._on_rushes_changed)
        rushes_tab.dialog_lines_changed.connect(self._on_rushes_changed)

    # ----- Takes ------------------------------------------------------------------------

    def get_dialog_lines(self) -> tuple[DialogLine, ...]:
        """The script's dialogs (read again when the rushes changed)."""
        self._read_takes()
        return self._dialog_lines

    def get_takes_by_dialog(self) -> dict[int, list[ClipPlace]]:
        """The takes of each dialog, by its line index (read again when the rushes changed)."""
        self._read_takes()
        return self._takes_by_dialog

    def reload(self) -> None:
        """The transcripts or the dialogs changed."""
        self._is_stale = True
        self.changed.emit()

    def _on_rushes_changed(self) -> None:
        self._is_stale = True
        if self.clip_editing.is_writing:  # an edit made in a block: the other areas show it, once it is done
            QTimer.singleShot(0, self, self.changed.emit)
        else:
            self.changed.emit()

    def _read_takes(self) -> None:
        dialog_lines = self._rushes_tab.dialog_linking.dialog_lines
        if not self._is_stale and dialog_lines is self._dialog_lines:
            return
        self._is_stale = False
        self._dialog_lines = dialog_lines
        transcripts = self._rushes_tab.get_rush_transcripts()
        self._takes_by_dialog = list_takes_by_dialog(transcripts, dialog_lines)
        # The clip blocks also show a dialog's improvisations (not counted as takes).
        self._clips_by_dialog = list_takes_by_dialog(transcripts, dialog_lines, is_improvisation_included=True)

    # ----- The source -------------------------------------------------------------------

    def has_sounds_for(self, line: ScriptSoundLine) -> bool:
        return isinstance(line, DialogLine)

    def list_sounds(self, line: DialogLine) -> list[ClipPlace]:
        self._read_takes()
        return list(self._clips_by_dialog.get(line.line_index, ()))

    def get_player_key(self, sound: ClipPlace) -> ClipPlace:
        return sound

    def build_player(self, section: LineSection, sound: ClipPlace) -> ClipBlock | None:
        rush_path, row = sound
        clip_block = self.clip_editing.build_clip_block(Path(rush_path), row)
        if clip_block is not None:
            self._blocks.add(clip_block)
            self._show_match(clip_block, section.line)
        return clip_block

    def update_player(self, player: ClipBlock, section: LineSection, sound: ClipPlace) -> bool:
        transcript = self._rushes_tab.get_transcript(player.rush_path)
        rush_block = self._rushes_tab.find_block(player.rush_path)
        if transcript is None or rush_block is None or player.row >= len(transcript.segments):
            return False
        is_current = (
            player.segment == transcript.segments[player.row]
            and player.get_chosen_kind() == transcript.clip_marks[player.row].kind
            and player.is_loaded() == rush_block.is_loaded()
        )
        if is_current:
            player.volume.set_gain(self._rushes_tab.get_rush_gain(player.rush_path))
            self._show_match(player, section.line)
        return is_current

    def get_title(self, line: DialogLine, player_count: int) -> str:
        return self.tr("Takes of {0} ({1})").format(format_dialog_label(line), player_count)

    def get_empty_text(self, line: DialogLine) -> str:
        return self.tr("No take of this dialog in the rushes")

    def build_bottom(self, section: LineSection) -> SectionPart:
        similar_clips = SimilarClipsPart(self)
        similar_clips.similar_clips_table.link_here_requested.connect(
            lambda rush_path, first_row, last_row: self.clip_editing.link_clip(
                Path(rush_path), first_row, section.line, last_row
            )
        )
        similar_clips.similar_clips_table.play_requested.connect(self._play_passage)
        return similar_clips

    def list_similar_clips(self, dialog_line: DialogLine) -> list[SimilarClipRow]:
        """The possible takes of `dialog_line` (clips close to it, lines to join), with the dialog each is linked to."""
        self._read_takes()
        transcripts = self._rushes_tab.get_rush_transcripts()
        transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
        dialog_texts = {other_line.line_index: other_line.text for other_line in self._dialog_lines}
        dialogs_by_index = {other_line.line_index: other_line for other_line in self._dialog_lines}
        similar_clips = []
        for possible_take in list_possible_takes(
            dialog_line, transcripts, self._get_split_takes(transcripts), self._dialog_lines
        ):
            transcript = transcripts_by_path[possible_take.rush_path]
            rows = range(possible_take.first_row, possible_take.last_row + 1)
            clip_link = transcript.clip_marks[possible_take.first_row].link
            linked_index = resolve_clip_link(clip_link, dialog_texts) if clip_link is not None else None
            linked_label = (
                format_dialog_label(dialogs_by_index[linked_index], _get_good_part(transcript, possible_take.first_row))
                if linked_index is not None
                else ""
            )
            similar_clips.append(
                SimilarClipRow(
                    possible_take.rush_path,
                    possible_take.first_row,
                    possible_take.last_row,
                    transcript.segments[rows[0]].start_seconds,
                    transcript.segments[rows[-1]].end_seconds,
                    " + ".join(transcript.segments[row].text for row in rows),
                    possible_take.similarity,
                    linked_label,
                )
            )
        return similar_clips

    def has_takes(self, dialog_line: DialogLine) -> bool:
        """True when the dialog has a take."""
        return bool(self.list_sounds(dialog_line))

    def _show_match(self, clip_block: ClipBlock, dialog_line: DialogLine) -> None:
        transcript = self._rushes_tab.get_transcript(clip_block.rush_path)
        is_linked_by_user = transcript is not None and transcript.clip_marks[clip_block.row].is_link_set_by_user
        similarity = measure_similarity(clip_block.segment.text, dialog_line.text, get_matching_settings())
        clip_block.match_label.show_match(similarity, self.tr("Linked by you") if is_linked_by_user else "")

    def _get_split_takes(self, transcripts: tuple[RushTranscript, ...]) -> dict[str, list[SplitTake]]:
        """The lines of each rush that seem to be one take (found once for these transcripts)."""
        if transcripts != self._split_takes_found_in:
            self._split_takes_found_in = transcripts
            self._split_takes_by_path = {
                transcript.rush_path: find_split_takes(transcript, self._dialog_lines) for transcript in transcripts
            }
        return self._split_takes_by_path

    def _list_blocks(self) -> list[ClipBlock]:
        return [clip_block for clip_block in self._blocks if isValid(clip_block)]

    def _play_passage(self, rush_path: str, start_seconds: float, end_seconds: float) -> None:
        """Play a possible take in its rush (the clip blocks of the takes stop)."""
        rush_block = self._rushes_tab.find_block(Path(rush_path))
        if rush_block is None:
            return
        for clip_block in self._list_blocks():
            clip_block.pause()
        rush_block.play_clip(start_seconds, end_seconds)


class SimilarClipsPart(SectionPart):
    """Under a dialog alone: the clips close to it that are not its takes, folded unless it has none."""

    def __init__(self, takes_source: TakesSource) -> None:
        super().__init__()
        self._takes_source = takes_source
        self.similar_clips_table = SimilarClipsTable()
        self.similar_clips_section = CollapsibleSection(self.similar_clips_table)
        self.similar_clips_section.header_button.setChecked(False)
        self._shown_line: DialogLine | None = None
        part_layout = QVBoxLayout(self)
        part_layout.setContentsMargins(0, 0, 0, 0)
        part_layout.addWidget(self.similar_clips_section)

    def show_line(self, line: ScriptSoundLine, is_alone: bool) -> None:
        self.setVisible(is_alone)
        if not is_alone:
            return
        self.similar_clips_table.set_similar_clips(self._takes_source.list_similar_clips(line))
        similar_count = self.similar_clips_table.count_shown()
        is_take_missing = not self._takes_source.has_takes(line)
        if self._shown_line != line or is_take_missing:  # else as the user left it
            self.similar_clips_section.header_button.setChecked(is_take_missing and similar_count > 0)
        self._shown_line = line
        title = self.tr("Possible takes ({0})") if is_take_missing else self.tr("Similar clips not linked here ({0})")
        self.similar_clips_section.set_title(title.format(similar_count))


def _get_good_part(transcript: RushTranscript, row: int) -> tuple[int, int] | None:
    """The part of its dialog a clip is a good take of (None: the whole dialog, or an attempt)."""
    clip_marks = transcript.clip_marks[row]
    return clip_marks.link.part if clip_marks.link is not None and clip_marks.kind == TakeKind.GOOD else None
