"""Every clip of the rushes, for Rushes ▸ Takes: linked to a dialog or not, whatever its kind (a clip's character is
its dialog's speaker; the tab filters on rush, character — or "not linked" — and kind).

Outtakes and bloopers keep their link (they are set aside, not unlinked), so they are listed too, as are clips with no
kind yet. The takes come in dialog order (the script's), then in recording order (the rushes'
order, then the clips'). Each take's score is how alike the clip and its dialog are (`measure_similarity`, the
"Similarity to its dialog" of the Rushes tab).
"""

from dataclasses import dataclass

from easy_saga.core.episode.rushes.dialog_matching import (
    DEFAULT_MATCHING_SETTINGS,
    MatchingSettings,
    measure_similarity,
)
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine


@dataclass(frozen=True)
class CharacterTake:
    """One clip of a rush, linked to a dialog (its character: `dialog_line.speaker`) or not.

    Attributes:
        rush_path, row: The clip (its rush, its row in the rush's transcript).
        dialog_line: The dialog it is linked to (None: linked to none, so to no character).
        text: What the clip says.
        start_seconds: Where it starts in its rush.
        kind: Its kind (None: not decided).
        is_kind_set_by_user: The user chose the kind (else the linking did).
        similarity: How alike the clip and its dialog are (0–1; None without a dialog).
    """

    rush_path: str
    row: int
    dialog_line: DialogLine | None
    text: str
    start_seconds: float
    kind: TakeKind | None
    is_kind_set_by_user: bool
    similarity: float | None

    @property
    def speaker(self) -> str | None:
        """Its character, as shown (None: not linked)."""
        return self.dialog_line.speaker if self.dialog_line is not None else None

    @property
    def speakers(self) -> tuple[str, ...]:
        """Its characters (none: not linked)."""
        return self.dialog_line.speakers if self.dialog_line is not None else ()


def list_rush_clips(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    settings: MatchingSettings = DEFAULT_MATCHING_SETTINGS,
) -> list[CharacterTake]:
    """Every clip of the rushes: the ones linked to a dialog of the script in dialog order, then recording order;
    then the ones linked to none (or to a dialog gone from the script), in recording order."""
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    script_order = {dialog_line.line_index: position for position, dialog_line in enumerate(dialog_lines)}
    found = []
    for rush_number, transcript in enumerate(transcripts):
        for row, (segment, clip_marks) in enumerate(zip(transcript.segments, transcript.clip_marks)):
            line_index = resolve_clip_link(clip_marks.link, dialog_texts) if clip_marks.link is not None else None
            dialog_line = dialogs_by_index[line_index] if line_index is not None else None
            take = CharacterTake(
                transcript.rush_path,
                row,
                dialog_line,
                segment.text,
                segment.start_seconds,
                clip_marks.kind,
                clip_marks.is_kind_set_by_user,
                measure_similarity(segment.text, dialog_line.text, settings) if dialog_line is not None else None,
            )
            dialog_order = script_order[line_index] if line_index is not None else len(dialog_lines)
            found.append(((dialog_order, rush_number, row), take))
    return [take for _order, take in sorted(found, key=lambda order_take: order_take[0])]
