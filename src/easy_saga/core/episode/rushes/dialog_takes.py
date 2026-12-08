"""The takes of the rushes' clips, by dialog and by character: the clips linked to a dialog still in the script,
outtakes and clips that are not takes left out (moved out of `dialog_matching.py`, which links them)."""

from collections.abc import Iterator

from easy_saga.core.episode.rushes.rush_transcript import (
    NOT_TAKE_KINDS,
    RushTranscript,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

ClipPlace = tuple[str, int]  # (rush path, row in its transcript)


def list_takes_by_dialog(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    is_improvisation_included: bool = False,
) -> dict[int, list[ClipPlace]]:
    """The takes of each dialog (by its first line index), in recording order; with its improvisations when asked
    (they are linked to the dialog they follow, but never count as one of its takes)."""
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    takes_by_dialog: dict[int, list[ClipPlace]] = {}
    for transcript in transcripts:
        for row, clip_marks in enumerate(transcript.clip_marks):
            is_included_improvisation = is_improvisation_included and clip_marks.kind == TakeKind.IMPROVISATION
            if clip_marks.link is None or is_outtake(transcript, row):
                continue
            if clip_marks.kind in NOT_TAKE_KINDS and not is_included_improvisation:
                continue
            line_index = resolve_clip_link(clip_marks.link, dialog_texts)
            if line_index is not None:
                takes_by_dialog.setdefault(line_index, []).append((transcript.rush_path, row))
    return takes_by_dialog


def count_takes_by_speaker(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], voice: int | None = None
) -> list[tuple[str, int]]:
    """The characters of a rush (of one of its voices, when `voice` is given): the speakers of the dialogs its clips
    are linked to, with their number of takes, most takes first (then in the order they first speak in the rush)."""
    take_counts: dict[str, int] = {}
    for _row, dialog_line in _iter_takes(transcript, dialog_lines, voice):
        take_counts[dialog_line.speaker] = take_counts.get(dialog_line.speaker, 0) + 1
    return sorted(take_counts.items(), key=lambda speaker_count: -speaker_count[1])  # stable: first speech order


def count_takes_by_character(transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> list[tuple[str, int]]:
    """Like `count_takes_by_speaker`, but a take of a dialog said by several characters counts for each of them."""
    take_counts: dict[str, int] = {}
    for _row, dialog_line in _iter_takes(transcript, dialog_lines, None):
        for character_name in dialog_line.speakers:
            take_counts[character_name] = take_counts.get(character_name, 0) + 1
    return sorted(take_counts.items(), key=lambda name_count: -name_count[1])  # stable: first speech order


def list_take_rows(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], speaker: str, voice: int | None = None
) -> list[int]:
    """The rows of the clips that are takes of `speaker` (said by `voice`, when given), in order."""
    return [row for row, dialog_line in _iter_takes(transcript, dialog_lines, voice) if dialog_line.speaker == speaker]


def _iter_takes(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], voice: int | None
) -> Iterator[tuple[int, DialogLine]]:
    """Each take of the rush (a clip linked to a dialog still in the script, not an outtake): (row, its dialog)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    for row, clip_marks in enumerate(transcript.clip_marks):
        if clip_marks.link is None or clip_marks.kind in NOT_TAKE_KINDS or is_outtake(transcript, row):
            continue
        if voice is not None and clip_marks.voice != voice:
            continue
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is not None:
            yield row, dialogs_by_index[line_index]
