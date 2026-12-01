"""A new clip linked at once, and the lines that seem to be one take, without reading the whole script.

The recording follows the script: a clip is a take of a dialog between the dialog of the last take before it and
the dialog of the next take after it (the "window"). A new clip (two lines joined, a line split, a line written by
hand) is compared with the dialogs of its window only, so it is linked at once (`link_new_clip`).

A dialog the speech to text cut into several lines, and said with other words, is not joined by the automatic
linking (`dialog_matching`: a join must be a good take). `find_split_takes` finds those lines: consecutive clips of
one voice, close together, that together look more like a dialog of their window than each one alone. The user joins
them, then links the new clip. `list_possible_takes` gives both, the single clips and the split takes, as the
possible takes of a dialog that has none; a clip linked to another character's dialog is never one (the user can still
link it elsewhere from the Rushes tab).
"""

import bisect
from dataclasses import dataclass, replace

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import PossibleTakeRules
from easy_saga.core.episode.rushes.dialog_matching import (
    find_similar_clips,
    score_clip,
)
from easy_saga.core.episode.rushes.rush_transcript import (
    SET_ASIDE_KINDS,
    ClipLink,
    RushTranscript,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# Lines joined that look like a dialog, more than each line alone, seem to be one take of it (measured on Luc's rush:
# "Et maintenant" + "Où est-ce qu'on va ?" for "Et maintenant ? Où va-t'on ?" is 57 %).


@dataclass(frozen=True)
class SplitTake:
    """Consecutive lines of a transcript that seem to be one take of a dialog, once joined."""

    first_row: int
    last_row: int
    dialog_line: DialogLine
    similarity: float


@dataclass(frozen=True)
class PossibleTake:
    """Lines of a rush (one, or several to join) that may be a take of a dialog, and how alike they are."""

    rush_path: str
    first_row: int
    last_row: int
    similarity: float


def list_possible_takes(
    dialog_line: DialogLine,
    transcripts: tuple[RushTranscript, ...],
    split_takes_by_path: dict[str, list[SplitTake]],
    dialog_lines: tuple[DialogLine, ...],
) -> list[PossibleTake]:
    """The clips close to `dialog_line` but not its takes, and the split takes that seem to be it, best first; lines
    linked to a dialog of another character (of `dialog_lines`, the script's) are left out: they are someone else's."""
    possible_takes = [
        PossibleTake(rush_path, row, row, similarity)
        for rush_path, row, similarity in find_similar_clips(dialog_line, transcripts)
    ]
    for rush_path, split_takes in split_takes_by_path.items():
        possible_takes.extend(
            PossibleTake(rush_path, split_take.first_row, split_take.last_row, split_take.similarity)
            for split_take in split_takes
            if split_take.dialog_line == dialog_line
        )
    transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
    dialog_texts = {other_line.line_index: other_line.text for other_line in dialog_lines}
    speakers_by_index = {other_line.line_index: other_line.speaker for other_line in dialog_lines}

    def is_another_characters(possible_take: PossibleTake) -> bool:
        transcript = transcripts_by_path[possible_take.rush_path]
        for row in range(possible_take.first_row, possible_take.last_row + 1):
            clip_link = transcript.clip_marks[row].link
            linked_index = resolve_clip_link(clip_link, dialog_texts) if clip_link is not None else None
            if linked_index is not None and speakers_by_index[linked_index] != dialog_line.speaker:
                return True
        return False

    kept_takes = [possible_take for possible_take in possible_takes if not is_another_characters(possible_take)]
    return sorted(kept_takes, key=lambda possible_take: -possible_take.similarity)


def link_new_clip(
    transcript: RushTranscript,
    row: int,
    dialog_lines: tuple[DialogLine, ...],
    excluded_speakers: frozenset[str] = frozenset(),
) -> RushTranscript:
    """The transcript with clip `row` linked to the dialog of its window it is a take of (automatic link and kind;
    unchanged when it is a take of none, or when the user linked it).

    Args:
        excluded_speakers: The characters the clip's voice cannot be playing (`dialog_coverage`).
    """
    clip_marks = transcript.clip_marks[row]
    if clip_marks.is_link_set_by_user or is_outtake(transcript, row):
        return transcript
    take_places = _TakePlaces(transcript, dialog_lines)
    window = take_places.list_window(row, row, excluded_speakers)
    scored_dialog = score_clip(transcript.segments[row].text, window)
    if scored_dialog is None or scored_dialog.take_kind is None:
        return transcript
    dialog_line = scored_dialog.dialog_line
    linked_marks = replace(
        clip_marks,
        link=ClipLink(dialog_line.line_index, dialog_line.text),
        kind=clip_marks.kind if clip_marks.is_kind_set_by_user else scored_dialog.take_kind,
    )
    marks = transcript.clip_marks[:row] + (linked_marks,) + transcript.clip_marks[row + 1 :]
    return replace(transcript, clip_marks=marks)


def find_split_takes(transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> list[SplitTake]:
    """The groups of consecutive lines that seem to be one take each (a line is in one group at most)."""
    take_places = _TakePlaces(transcript, dialog_lines)
    split_takes = []
    row = 0
    while row < len(transcript.segments):
        split_take = _find_split_take_from(transcript, row, take_places)
        if split_take is None:
            row += 1
        else:
            split_takes.append(split_take)
            row = split_take.last_row + 1
    return split_takes


def _find_split_take_from(transcript: RushTranscript, first_row: int, take_places: "_TakePlaces") -> SplitTake | None:
    """The best group starting at `first_row`: 2 or 3 lines, more like a dialog together than each one alone."""
    best_split_take = None
    alone_similarities: list[float] = []
    largest_clip_count = get_configuration().rushes.matching.join_largest_clip_count
    for last_row in range(first_row, min(first_row + largest_clip_count, len(transcript.segments))):
        if not _can_be_in_split_take(transcript, first_row, last_row):
            break
        window = take_places.list_window(first_row, last_row, frozenset())
        alone_scored = score_clip(transcript.segments[last_row].text, window)
        alone_similarities.append(alone_scored.similarity if alone_scored is not None else 0.0)
        if last_row == first_row:
            continue
        joined_text = " ".join(segment.text for segment in transcript.segments[first_row : last_row + 1])
        joined_scored = score_clip(joined_text, window)
        if joined_scored is None or joined_scored.similarity < _get_rules().split_take_smallest_similarity:
            continue
        if joined_scored.similarity <= max(alone_similarities):
            continue
        if best_split_take is None or joined_scored.similarity > best_split_take.similarity:
            best_split_take = SplitTake(first_row, last_row, joined_scored.dialog_line, joined_scored.similarity)
    return best_split_take


def _can_be_in_split_take(transcript: RushTranscript, first_row: int, row: int) -> bool:
    """A line the user did not link, not set aside, of the first line's voice, said just after the line before."""
    clip_marks = transcript.clip_marks[row]
    if clip_marks.is_link_set_by_user or is_outtake(transcript, row) or not transcript.segments[row].text.strip():
        return False
    if row == first_row:
        return True
    if clip_marks.voice != transcript.clip_marks[first_row].voice:
        return False
    pause_seconds = transcript.segments[row].start_seconds - transcript.segments[row - 1].end_seconds
    return pause_seconds <= get_configuration().rushes.matching.join_largest_pause_seconds


class _TakePlaces:
    """Where the takes of a transcript are in the script (improvisations too: they follow their dialog)."""

    def __init__(self, transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> None:
        self._dialog_lines = dialog_lines
        dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
        positions_by_line_index = {line.line_index: position for position, line in enumerate(dialog_lines)}
        self._take_rows: list[int] = []
        self._take_positions: list[int] = []
        for row, clip_marks in enumerate(transcript.clip_marks):
            is_take = clip_marks.kind not in SET_ASIDE_KINDS and clip_marks.kind != TakeKind.NOT_A_TAKE
            if clip_marks.link is None or not is_take or is_outtake(transcript, row):
                continue
            line_index = resolve_clip_link(clip_marks.link, dialog_texts)
            if line_index is not None:
                self._take_rows.append(row)
                self._take_positions.append(positions_by_line_index[line_index])

    def list_window(self, first_row: int, last_row: int, excluded_speakers: frozenset[str]) -> tuple[DialogLine, ...]:
        """The dialogs from the last take before `first_row` to the next take after `last_row`, without the excluded
        speakers. At most `largest_window_dialogs` from the take on one side when there is none (or it is far) on
        the other; the whole script when the transcript has no take yet."""
        before_count = bisect.bisect_left(self._take_rows, first_row)
        after_index = bisect.bisect_right(self._take_rows, last_row)
        start = self._take_positions[before_count - 1] if before_count else 0
        has_next_take = after_index < len(self._take_rows)
        end = self._take_positions[after_index] if has_next_take else len(self._dialog_lines) - 1
        if before_count:
            end = min(end, start + _get_rules().largest_window_dialogs)
        elif has_next_take:
            start = max(0, end - _get_rules().largest_window_dialogs)
        window = self._dialog_lines[min(start, end) : max(start, end) + 1]
        return tuple(dialog_line for dialog_line in window if dialog_line.speaker not in excluded_speakers)


def _get_rules() -> PossibleTakeRules:
    return get_configuration().rushes.possible_takes
