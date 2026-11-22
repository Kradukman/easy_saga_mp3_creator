"""Which characters a voice of a rush really plays: the share of each character's dialogs it has takes of.

A rush records almost all the dialogs of its character(s): a character barely covered by a voice of the rush (or the
rush, before its voices are found) is a mistake of the linking, not a take (e.g. 1 of Han's 21 dialogs in Luc's
rush). Its clips get the automatic kind Outtake, their link kept (hidden), decided again at each linking.
"""

from collections import Counter
from dataclasses import dataclass, replace

from easy_saga.core.episode.rushes.rush_transcript import (
    NOT_TAKE_KINDS,
    RushTranscript,
    SET_ASIDE_KINDS,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# Under this share of a character's dialogs in a voice of a rush: the character is not recorded there (tuned on the
# example: the characters really recorded cover 43 % or more, the stray ones 17 % or less).
STRAY_DIALOG_COVERAGE = 0.25


@dataclass(frozen=True)
class DialogCoverage:
    """How many of a character's dialogs a voice of a rush has takes of, of all its dialogs in the script."""

    covered: int
    total: int

    def is_stray(self) -> bool:
        return self.covered < STRAY_DIALOG_COVERAGE * self.total


CoverageKey = tuple[int | None, str]  # (voice, None before the voices are found; character)


def measure_dialog_coverage(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]
) -> dict[CoverageKey, DialogCoverage]:
    """For each voice of the rush and each character it is linked to: the character's dialogs it covers. Counted:
    the linked clips, the stray ones too, but not those the user set aside (by their kind, or their voice)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    dialog_totals = Counter(dialog_line.speaker for dialog_line in dialog_lines)
    covered_dialogs: dict[CoverageKey, set[int]] = {}
    for clip_marks in transcript.clip_marks:
        is_set_aside_by_user = clip_marks.is_kind_set_by_user and clip_marks.kind in SET_ASIDE_KINDS
        is_not_a_take = clip_marks.kind in NOT_TAKE_KINDS
        if (
            clip_marks.link is None
            or is_set_aside_by_user
            or is_not_a_take
            or clip_marks.voice in transcript.outtake_voices
        ):
            continue
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is not None:
            coverage_key = (clip_marks.voice, dialogs_by_index[line_index].speaker)
            covered_dialogs.setdefault(coverage_key, set()).add(line_index)
    return {
        coverage_key: DialogCoverage(len(line_indexes), dialog_totals[coverage_key[1]])
        for coverage_key, line_indexes in covered_dialogs.items()
    }


def without_automatic_outtakes(transcript: RushTranscript) -> RushTranscript:
    """The stray clips of the last linking, back to no kind: they are decided again."""
    return replace(
        transcript,
        clip_marks=tuple(
            replace(clip_marks, kind=None)
            if clip_marks.kind in SET_ASIDE_KINDS and not clip_marks.is_kind_set_by_user
            else clip_marks
            for clip_marks in transcript.clip_marks
        ),
    )


def set_aside_stray_takes(transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]) -> RushTranscript:
    """The automatic takes of a character barely covered by their voice become outtakes (the user's marks stay)."""
    coverages = measure_dialog_coverage(transcript, dialog_lines)
    stray_keys = {coverage_key for coverage_key, coverage in coverages.items() if coverage.is_stray()}
    if not stray_keys:
        return transcript
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    checked_marks = []
    for row, clip_marks in enumerate(transcript.clip_marks):
        is_automatic_take = not (clip_marks.is_link_set_by_user or clip_marks.is_kind_set_by_user)
        line_index = resolve_clip_link(clip_marks.link, dialog_texts) if clip_marks.link is not None else None
        is_stray = (
            line_index is not None
            and not is_outtake(transcript, row)
            and (clip_marks.voice, dialogs_by_index[line_index].speaker) in stray_keys
        )
        checked_marks.append(
            replace(clip_marks, kind=TakeKind.OUTTAKE) if is_automatic_take and is_stray else clip_marks
        )
    return replace(transcript, clip_marks=tuple(checked_marks))
