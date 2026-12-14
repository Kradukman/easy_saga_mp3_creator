"""The script's lines under Reaper's playhead: the dialog a heard clip plays, or what lies between two dialogs.

`map_dialog_clips` links each heard clip of the Reaper project (`core/reaper/reaper_project_clips.py`) to a dialog of
the script, once per reading of the project:
- by its rush: the clip plays a passage of a rush; the transcript's segment it covers most is a clip of the rushes,
  linked to a dialog (`resolve_clip_link`);
- else by its name: the montage names clips "<kind>: <dialog beginning>" ("Good: Où étais-tu ?").
A clip linked to no dialog (music, ambiance, a sound) does not count.

`find_playhead_lines` gives the lines to highlight at a moment of the project:
- on clips: the lines of each of their dialogs (two heard clips of two dialogs: both);
- between clips: the script's lines between the dialog of the clip before and the dialog of the clip after (before the
  first clip: from the script's start; after the last: up to its end) that are directions (indication, sound design,
  music, place) or notes (`list_between_line_indexes`).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from easy_saga.core.common.path_keys import make_path_key
from easy_saga.core.common.text_folding import fold_text
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import get_line_type
from easy_saga.core.reaper.reaper_project_clips import ProjectClip

_NAME_SEPARATOR = ": "  # between a montage clip's kind and its dialog's beginning
_CUT_MARK = "…"  # ends a dialog's beginning cut in a clip's name


@dataclass(frozen=True)
class DialogClip:
    """A heard clip of the project and the dialog it plays (its first script line)."""

    position: float
    end: float
    dialog_line_index: int


@dataclass(frozen=True)
class PlayheadLines:
    """The script lines to highlight: those of the dialogs played, or those between two dialogs."""

    line_indexes: tuple[int, ...] = ()
    is_on_dialog: bool = False


def map_dialog_clips(
    clips: Sequence[ProjectClip], transcripts: Sequence[RushTranscript], dialog_lines: Sequence[DialogLine]
) -> list[DialogClip]:
    """The heard clips that play a dialog, with it, in project order."""
    # Reaper may write a rush's path another way than the app (on Windows: case, separators): compared by key.
    transcripts_by_path = {make_path_key(transcript.rush_path): transcript for transcript in transcripts}
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    dialog_clips = []
    for clip in clips:
        line_index = _find_dialog_by_rush(clip, transcripts_by_path.get(make_path_key(clip.source_path)), dialog_texts)
        if line_index is None:
            line_index = _find_dialog_by_name(clip.name, dialog_lines)
        if line_index is not None:
            dialog_clips.append(DialogClip(clip.position, clip.end, line_index))
    return dialog_clips


def find_playhead_lines(
    dialog_clips: Sequence[DialogClip],
    seconds: float,
    dialog_lines: Sequence[DialogLine],
    between_line_indexes: Collection[int],
    line_count: int,
) -> PlayheadLines:
    """The lines to highlight when the playhead is at `seconds` (see the module's docstring)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    played = sorted({clip.dialog_line_index for clip in dialog_clips if clip.position <= seconds < clip.end})
    if played:
        line_indexes = [
            line_index
            for first_index in played
            for line_index in range(first_index, dialogs_by_index[first_index].last_line_index + 1)
        ]
        return PlayheadLines(tuple(line_indexes), is_on_dialog=True)
    clips_before = [clip for clip in dialog_clips if clip.end <= seconds]
    clips_after = [clip for clip in dialog_clips if clip.position > seconds]
    after_line = (
        dialogs_by_index[max(clips_before, key=lambda clip: clip.end).dialog_line_index].last_line_index
        if clips_before
        else -1
    )
    before_line = min(clips_after, key=lambda clip: clip.position).dialog_line_index if clips_after else line_count
    first_line, last_line = sorted((after_line, before_line))  # a montage may play the script out of order
    between = tuple(line_index for line_index in sorted(between_line_indexes) if first_line < line_index < last_line)
    return PlayheadLines(between)


def list_between_line_indexes(analyzed_script: AnalyzedScript) -> frozenset[int]:
    """The lines highlighted between two dialogs: those holding a direction (indication, sound design, music, place)
    or a note."""
    return frozenset(
        classified_line.line_index
        for classified_line in analyzed_script.classified_lines
        if any(
            get_line_type(segment.element_type).is_direction or get_line_type(segment.element_type).is_note
            for segment in classified_line.segments
        )
    )


def _find_dialog_by_rush(
    clip: ProjectClip, transcript: RushTranscript | None, dialog_texts: Mapping[int, str]
) -> int | None:
    """The dialog of the transcript's segment the clip covers most, when that segment is linked to one."""
    if transcript is None:
        return None
    clip_start, clip_end = clip.source_offset, clip.source_offset + clip.length
    best_row, best_overlap = None, 0.0
    for row, segment in enumerate(transcript.segments):
        overlap = min(clip_end, segment.end_seconds) - max(clip_start, segment.start_seconds)
        if overlap > best_overlap:
            best_row, best_overlap = row, overlap
    if best_row is None or transcript.clip_marks[best_row].link is None:
        return None
    return resolve_clip_link(transcript.clip_marks[best_row].link, dialog_texts)


def _find_dialog_by_name(clip_name: str, dialog_lines: Sequence[DialogLine]) -> int | None:
    """The dialog a montage clip's name begins ("Good: Où étais-tu ?"), case and accents ignored."""
    _kind, separator, beginning = clip_name.partition(_NAME_SEPARATOR)
    folded_beginning = fold_text((beginning if separator else clip_name).removesuffix(_CUT_MARK).strip())
    if not folded_beginning:
        return None
    return next(
        (
            dialog_line.line_index
            for dialog_line in dialog_lines
            if fold_text(dialog_line.text).startswith(folded_beginning)
        ),
        None,
    )
