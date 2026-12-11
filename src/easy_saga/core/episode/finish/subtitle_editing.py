"""The user's changes to the finished episode's subtitles, as in the Rushes' transcript: each returns new subtitles.

Rows are found by their index in `FinalSubtitles.rows` (in time order: a change of time puts the row back in order).
A changed row is marked edited (kept when the analysis runs again) and checked (the user saw it), except a check
taken away.
"""

from dataclasses import replace

from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind


def with_row_text(subtitles: FinalSubtitles, row_index: int, text: str) -> FinalSubtitles:
    """The subtitles with the text of one row replaced (spaces around it removed)."""
    return _with_changed_rows(subtitles, {row_index: _edited(subtitles.rows[row_index], text=text.strip())})


def with_row_times(
    subtitles: FinalSubtitles, row_index: int, start_seconds: float, end_seconds: float
) -> FinalSubtitles:
    """The row shown from `start` to `end` (swapped when given the other way)."""
    start_seconds, end_seconds = sorted((max(0.0, start_seconds), max(0.0, end_seconds)))
    changed_row = _edited(subtitles.rows[row_index], start_seconds=start_seconds, end_seconds=end_seconds)
    return _with_changed_rows(subtitles, {row_index: changed_row})


def with_rows_speaker(subtitles: FinalSubtitles, row_indexes: list[int], speaker: str) -> FinalSubtitles:
    """The subtitles with those rows given to `speaker`."""
    return _with_changed_rows(
        subtitles, {row_index: _edited(subtitles.rows[row_index], speaker=speaker) for row_index in row_indexes}
    )


def with_rows_kind(subtitles: FinalSubtitles, row_indexes: list[int], kind: SubtitleKind) -> FinalSubtitles:
    """The subtitles with those rows of kind `kind` (dialog, sound…)."""
    return _with_changed_rows(
        subtitles, {row_index: _edited(subtitles.rows[row_index], kind=kind) for row_index in row_indexes}
    )


def with_rows_checked(subtitles: FinalSubtitles, row_indexes: list[int], is_checked: bool) -> FinalSubtitles:
    """Checked (seen and accepted) or not; a row checked or unchecked is kept when the analysis runs again."""
    return _with_changed_rows(
        subtitles,
        {row_index: replace(subtitles.rows[row_index], is_checked=is_checked) for row_index in row_indexes},
    )


def without_row(subtitles: FinalSubtitles, row_index: int) -> FinalSubtitles:
    """The subtitles without one row."""
    return replace(subtitles, rows=subtitles.rows[:row_index] + subtitles.rows[row_index + 1 :])


def with_added_row(subtitles: FinalSubtitles, start_seconds: float, end_seconds: float) -> FinalSubtitles:
    """A new empty dialog row from `start` to `end` (a passage selected on the waveform), to be typed."""
    new_row = SubtitleRow(start_seconds, end_seconds, SubtitleKind.DIALOG, SubtitleStatus.ADDED, "", "", is_edited=True)
    return replace(subtitles, rows=_sort_rows([*subtitles.rows, new_row]))


def with_rows_joined(subtitles: FinalSubtitles, row_index: int) -> FinalSubtitles:
    """The row and the next one as one: from the first's start to the latest end, their texts one after the other,
    the first's speaker and script line."""
    first_row, next_row = subtitles.rows[row_index], subtitles.rows[row_index + 1]
    joined_row = _edited(
        first_row,
        end_seconds=max(first_row.end_seconds, next_row.end_seconds),
        text=f"{first_row.text} {next_row.text}".strip(),
        heard_text=f"{first_row.heard_text} {next_row.heard_text}".strip(),
    )
    rows = [*subtitles.rows[:row_index], joined_row, *subtitles.rows[row_index + 2 :]]
    return replace(subtitles, rows=tuple(rows))


def can_split_row(row: SubtitleRow, at_seconds: float) -> bool:
    """The time is inside the row and its text has two words or more to share out."""
    return row.start_seconds < at_seconds < row.end_seconds and len(row.text.split()) >= 2


def with_row_split(subtitles: FinalSubtitles, row_index: int, at_seconds: float) -> FinalSubtitles:
    """The row cut in two at `at_seconds`; its words shared out by the time on each side (both keep the speaker)."""
    row = subtitles.rows[row_index]
    words = row.text.split()
    share = (at_seconds - row.start_seconds) / (row.end_seconds - row.start_seconds)
    cut_index = min(len(words) - 1, max(1, round(len(words) * share)))
    first_row = _edited(row, end_seconds=at_seconds, text=" ".join(words[:cut_index]))
    second_row = _edited(row, start_seconds=at_seconds, text=" ".join(words[cut_index:]))
    rows = [*subtitles.rows[:row_index], first_row, second_row, *subtitles.rows[row_index + 1 :]]
    return replace(subtitles, rows=tuple(rows))


def with_row_linked(subtitles: FinalSubtitles, row_index: int, item: FinishScriptItem) -> FinalSubtitles:
    """The row shows this line of the script (its text, speaker and kind), at the row's time."""
    row = subtitles.rows[row_index]
    relinked_statuses = (SubtitleStatus.ADDED, SubtitleStatus.REMOVED, SubtitleStatus.VARIED)
    status = SubtitleStatus.MATCHED if row.status in relinked_statuses else row.status  # the script's text now
    linked_row = _edited(
        row,
        kind=item.kind,
        status=status,
        speaker=item.speaker,
        text=item.shown_text,
        script_line_index=item.line_index,
        script_part=None,
    )
    return _with_changed_rows(subtitles, {row_index: linked_row})


def with_row_unlinked(subtitles: FinalSubtitles, row_index: int) -> FinalSubtitles:
    """The row is not a line of the script any more: it shows what was heard (or keeps its text when nothing was)."""
    row = subtitles.rows[row_index]
    unlinked_row = _edited(
        row, status=SubtitleStatus.ADDED, script_line_index=None, script_part=None, text=row.heard_text or row.text
    )
    return _with_changed_rows(subtitles, {row_index: unlinked_row})


def _edited(row: SubtitleRow, **changes: object) -> SubtitleRow:
    return replace(row, **changes, is_edited=True, is_checked=True)


def _with_changed_rows(subtitles: FinalSubtitles, changed_rows: dict[int, SubtitleRow]) -> FinalSubtitles:
    rows = [changed_rows.get(row_index, row) for row_index, row in enumerate(subtitles.rows)]
    return replace(subtitles, rows=_sort_rows(rows))


def _sort_rows(rows: list[SubtitleRow]) -> tuple[SubtitleRow, ...]:
    return tuple(sorted(rows, key=lambda row: (row.start_seconds, row.end_seconds)))
