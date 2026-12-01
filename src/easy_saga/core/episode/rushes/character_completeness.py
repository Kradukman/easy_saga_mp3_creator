"""Has every dialog of a character been recorded? Its dialogs in the script with at least one take, in any rush of
the episode (a bad take counts; an outtake is not a take: set aside by the user, or a clip of a character its voice
cannot be playing, see `dialog_coverage`)."""

from collections.abc import Iterable
from dataclasses import dataclass

from easy_saga.core.episode.rushes.dialog_matching import list_takes_by_dialog
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript


@dataclass(frozen=True)
class CharacterCompleteness:
    """How much of a character is recorded.

    Attributes:
        speaker: The character.
        recorded_count: Its dialogs with at least one take.
        missing: Its dialogs without a take, in script order.
    """

    speaker: str
    recorded_count: int
    missing: tuple[DialogLine, ...]

    @property
    def total(self) -> int:
        return self.recorded_count + len(self.missing)

    @property
    def percent(self) -> int:
        """Rounded down: 100 only when nothing is missing."""
        return self.recorded_count * 100 // self.total if self.total else 100


def measure_completeness(
    transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...], speakers: Iterable[str]
) -> list[CharacterCompleteness]:
    """The completeness of each of `speakers`, in their order, from the takes of every rush."""
    recorded_line_indexes = set(list_takes_by_dialog(transcripts, dialog_lines))
    completenesses = []
    for speaker in speakers:
        speaker_dialogs = [dialog_line for dialog_line in dialog_lines if speaker in dialog_line.speakers]
        missing = tuple(
            dialog_line for dialog_line in speaker_dialogs if dialog_line.line_index not in recorded_line_indexes
        )
        completenesses.append(CharacterCompleteness(speaker, len(speaker_dialogs) - len(missing), missing))
    return completenesses
