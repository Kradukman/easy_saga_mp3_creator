"""Every clip of the rushes, for Rushes ▸ Takes: linked to a dialog or not, whatever its kind (a clip's character is
its dialog's speaker; for a clip linked to no dialog, an improvisation or a new line, the one character its voice plays,
`dialog_coverage.find_voice_character`; the tab filters on rush, character — or "not linked" — and kind).

Outtakes and bloopers keep their link (they are set aside, not unlinked), so they are listed too, as are clips with no
kind yet. The takes come in dialog order (the script's), then in recording order (the rushes'
order, then the clips'). Each take's score is how alike the clip and its dialog are (`measure_similarity`, the
"Similarity to its dialog" of the Rushes tab).
"""

from dataclasses import dataclass

from easy_saga.core.episode.rushes.dialog_coverage import find_voice_character, find_voice_characters
from easy_saga.core.episode.rushes.dialog_matching import (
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
        voice_character: Without a dialog, the one character its voice plays (None: unknown).
        part: The part of its dialog it is a good take of (first, last word); None for the whole dialog, or an attempt
            (shown with its whole dialog).
    """

    rush_path: str
    row: int
    dialog_line: DialogLine | None
    text: str
    start_seconds: float
    kind: TakeKind | None
    is_kind_set_by_user: bool
    similarity: float | None
    voice_character: str | None = None
    part: tuple[int, int] | None = None

    @property
    def speaker(self) -> str | None:
        """Its character, as shown (None: not linked, and its voice tells none)."""
        return self.dialog_line.speaker if self.dialog_line is not None else self.voice_character

    @property
    def speakers(self) -> tuple[str, ...]:
        """Its characters (none: not linked, and its voice tells none)."""
        if self.dialog_line is not None:
            return self.dialog_line.speakers
        return (self.voice_character,) if self.voice_character else ()

    @property
    def is_speaker_from_voice(self) -> bool:
        """True when the speaker comes from the voice, the take being linked to no dialog."""
        return self.dialog_line is None and self.voice_character is not None


def list_rush_clips(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    settings: MatchingSettings | None = None,
) -> list[CharacterTake]:
    """Every clip of the rushes: the ones linked to a dialog of the script in dialog order, then recording order;
    then the ones linked to none (or to a dialog gone from the script), in recording order."""
    dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    script_order = {dialog_line.line_index: position for position, dialog_line in enumerate(dialog_lines)}
    found = []
    for rush_number, transcript in enumerate(transcripts):
        voice_characters = find_voice_characters(transcript, dialog_lines, {})
        for row, (segment, clip_marks) in enumerate(zip(transcript.segments, transcript.clip_marks, strict=True)):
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
                find_voice_character(voice_characters, clip_marks.voice) if dialog_line is None else None,
                clip_marks.link.part if dialog_line is not None and clip_marks.kind == TakeKind.GOOD else None,
            )
            dialog_order = script_order[line_index] if line_index is not None else len(dialog_lines)
            found.append(((dialog_order, rush_number, row), take))
    return [take for _order, take in sorted(found, key=lambda order_take: order_take[0])]
