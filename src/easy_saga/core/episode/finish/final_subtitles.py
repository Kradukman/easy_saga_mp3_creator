"""The finished episode's subtitles: one row per thing heard (a dialog, a sound) or per dialog cut, checked by the user.

Built from the script's items (`finish_script_items`), the heard lines linked to the dialogs (`transcript_alignment`)
and the sounds placed (`non_spoken_placement`). A row shows the script's text when it has one (right names and
spelling), else what the speech to text heard. Rows the analysis is not sure of start unchecked: added, moved, guessed.
The user's edits and checks are kept when the analysis runs again (`merge_user_edits`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind, build_part_text
from easy_saga.core.episode.finish.non_spoken_placement import PlacedSound, PlacementStatus
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, AlignmentStatus


class SubtitleStatus(Enum):
    """Where a row comes from: how sure the analysis is."""

    MATCHED = "matched"  # a dialog heard in the script's order
    VARIED = "varied"  # a dialog heard in the script's order, said in other words: the words heard are shown
    MOVED = "moved"  # a dialog heard elsewhere
    ADDED = "added"  # heard, not in the script (or added by the user)
    REMOVED = "removed"  # a dialog not heard: never in the SRT
    SOUND_HEARD = "sound_heard"  # a sound written by the speech to text
    SOUND_FOUND = "sound_found"  # a sound found by the sound models
    SOUND_GUESSED = "sound_guessed"  # a sound put in a silence


# The rows the user is asked to check: the analysis guessed them.
_UNSURE_STATUSES = frozenset({SubtitleStatus.MOVED, SubtitleStatus.ADDED, SubtitleStatus.SOUND_GUESSED})
_SOUND_STATUSES = {
    PlacementStatus.HEARD: SubtitleStatus.SOUND_HEARD,
    PlacementStatus.FOUND: SubtitleStatus.SOUND_FOUND,
    PlacementStatus.GUESSED: SubtitleStatus.SOUND_GUESSED,
}


@dataclass(frozen=True)
class SubtitleRow:
    """One subtitle.

    Attributes:
        start_seconds, end_seconds: When it shows (a sound found without its length: the same time; the SRT gives it
            the timing rules' length).
        kind: What it shows (each kind can be left out of the SRT).
        status: Where it comes from.
        speaker: Who speaks or makes the sound ("" for none).
        text: What it shows after the speaker's name.
        script_line_index: Its first line in the script (None: not in the script).
        heard_text: What the speech to text heard there ("" for a sound found or guessed, a dialog cut).
        similarity: How alike the heard words and the script's are, or the sound's score.
        is_edited: Changed by the user: kept when the analysis runs again.
        is_checked: Seen and accepted by the user (or sure enough).
        script_part: The span of its dialog's spoken words it shows (first, last), when the dialog is heard in parts
            (an exchange); None for the whole line.
    """

    start_seconds: float
    end_seconds: float
    kind: SubtitleKind
    status: SubtitleStatus
    speaker: str
    text: str
    script_line_index: int | None = None
    heard_text: str = ""
    similarity: float = 0.0
    is_edited: bool = False
    is_checked: bool = True
    script_part: tuple[int, int] | None = None

    @property
    def script_key(self) -> tuple[int, tuple[int, int] | None] | None:
        """Which line of the script, or which part of it, the row shows (None: not in the script)."""
        return (self.script_line_index, self.script_part) if self.script_line_index is not None else None

    @property
    def is_exported(self) -> bool:
        """In the SRT (when its kind is shown): every row but a dialog cut."""
        return self.status is not SubtitleStatus.REMOVED

    def build_shown_text(self) -> str:
        """What the subtitle shows: "Character: text", or the text alone for a sound of no one."""
        return f"{self.speaker}: {self.text}" if self.speaker else self.text


@dataclass(frozen=True)
class FinalSubtitles:
    """The rows in the order they are heard, and the signature of what they were computed from (`final_signature`)."""

    rows: tuple[SubtitleRow, ...] = ()
    signature: str = ""

    def list_rows_to_check(self, shown_kinds: frozenset[SubtitleKind]) -> list[int]:
        """The indexes of the rows that would be in the SRT and are not checked yet."""
        return [
            row_index
            for row_index, row in enumerate(self.rows)
            if row.is_exported and row.kind in shown_kinds and not row.is_checked
        ]

    def is_validated(self, shown_kinds: frozenset[SubtitleKind]) -> bool:
        """Every row that would be in the SRT is checked: the SRT can be saved."""
        return not self.list_rows_to_check(shown_kinds)


def build_subtitle_rows(
    items: Sequence[FinishScriptItem],
    aligned_lines: Sequence[AlignedLine],
    placed_sounds: Sequence[PlacedSound],
    segments: Sequence[SubtitleSegment],
    line_speakers: Mapping[int, str] | None = None,
) -> tuple[SubtitleRow, ...]:
    """Every row, by time: the dialogs heard or cut, the lines added (but those that are a sound; said by the
    character of `line_speakers`, found from their voices), the sounds."""
    items_by_order = {item.order: item for item in items}
    sound_segments = {sound.segment_index for sound in placed_sounds if sound.segment_index is not None}
    rows = [
        _build_dialog_row(line, items_by_order, line_speakers or {})
        for line in aligned_lines
        if not (line.status is AlignmentStatus.ADDED and line.segment_indexes[0] in sound_segments)
    ]
    rows += [_build_sound_row(sound, items_by_order[sound.item_order], segments) for sound in placed_sounds]
    rows.sort(key=lambda row: (row.start_seconds, row.end_seconds))
    return tuple(rows)


def merge_user_edits(previous_rows: Sequence[SubtitleRow], new_rows: Sequence[SubtitleRow]) -> tuple[SubtitleRow, ...]:
    """The new rows with the user's work kept: an edited row replaces the new row of its script line or part (or is
    added, for a row not in the script), a checked row stays checked when its new row has the same text."""
    edited_by_key = {row.script_key: row for row in previous_rows if row.is_edited and row.script_key is not None}
    checked_keys = {(row.script_key, row.text) for row in previous_rows if row.is_checked}
    merged = []
    for row in new_rows:
        if row.script_key in edited_by_key:
            merged.append(edited_by_key.pop(row.script_key))
        elif (row.script_key, row.text) in checked_keys:
            merged.append(replace(row, is_checked=True))
        else:
            merged.append(row)
    merged += edited_by_key.values()
    merged += [row for row in previous_rows if row.is_edited and row.script_line_index is None]
    merged.sort(key=lambda row: (row.start_seconds, row.end_seconds))
    return tuple(merged)


def _build_dialog_row(
    line: AlignedLine, items_by_order: dict[int, FinishScriptItem], line_speakers: Mapping[int, str]
) -> SubtitleRow:
    status = SubtitleStatus(line.status.value)
    if line.item_order is None:  # heard, not in the script: its own words, by the character of its voice if known
        return SubtitleRow(
            line.start_seconds,
            line.end_seconds,
            SubtitleKind.DIALOG,
            status,
            line_speakers.get(line.segment_indexes[0], ""),
            line.heard_text,
            heard_text=line.heard_text,
            is_checked=False,
        )
    item = items_by_order[line.item_order]
    if status is SubtitleStatus.VARIED:
        shown_text = line.heard_text  # what is said, by the dialog's character (a variation is not to check)
    else:
        shown_text = build_part_text(item, line.part) if line.part is not None else item.shown_text
    return SubtitleRow(
        line.start_seconds,
        line.end_seconds,
        item.kind,
        status,
        item.speaker,
        shown_text,
        item.line_index,
        line.heard_text,
        line.similarity,
        is_checked=status not in _UNSURE_STATUSES,
        script_part=line.part,
    )


def _build_sound_row(sound: PlacedSound, item: FinishScriptItem, segments: Sequence[SubtitleSegment]) -> SubtitleRow:
    status = _SOUND_STATUSES[sound.status]
    heard_text = segments[sound.segment_index].text if sound.segment_index is not None else ""
    return SubtitleRow(
        sound.start_seconds,
        sound.end_seconds,
        item.kind,
        status,
        item.speaker,
        item.shown_text,
        item.line_index,
        heard_text,
        sound.score,
        is_checked=status not in _UNSURE_STATUSES,
    )
