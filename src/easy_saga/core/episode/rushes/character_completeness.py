"""Has every dialog of a character been recorded? Its dialogs in the script with at least one take of the whole
dialog, in any rush of the episode (a bad take counts; an outtake is not a take: set aside by the user, or a clip of a
character its voice cannot be playing, see `dialog_coverage`), or whose good takes of parts cover it together.

A dialog said in parts (Joe's speech between Frank's lines, or line 1/3, 2/3, a mistake, then 3/3) is recorded when
its good parts, from any take of any rush in any order, cover its words (`good_take_coverage` of them); a failed part
never counts.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.rushes.dialog_matching import normalize_words
from easy_saga.core.episode.rushes.dialog_parts import count_covered_words
from easy_saga.core.episode.rushes.dialog_takes import list_takes_by_dialog
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine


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
        """The number of the character's dialogs: recorded and missing."""
        return self.recorded_count + len(self.missing)

    @property
    def percent(self) -> int:
        """Rounded down: 100 only when nothing is missing."""
        return self.recorded_count * 100 // self.total if self.total else 100


def measure_completeness(
    transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...], speakers: Iterable[str]
) -> list[CharacterCompleteness]:
    """The completeness of each of `speakers`, in their order, from the takes of every rush."""
    recorded_line_indexes = _list_recorded_dialogs(transcripts, dialog_lines)
    completenesses = []
    for speaker in speakers:
        speaker_dialogs = [dialog_line for dialog_line in dialog_lines if speaker in dialog_line.speakers]
        missing = tuple(
            dialog_line for dialog_line in speaker_dialogs if dialog_line.line_index not in recorded_line_indexes
        )
        completenesses.append(CharacterCompleteness(speaker, len(speaker_dialogs) - len(missing), missing))
    return completenesses


def _list_recorded_dialogs(transcripts: tuple[RushTranscript, ...], dialog_lines: tuple[DialogLine, ...]) -> set[int]:
    """The dialogs (by first line index) with a take of the whole dialog, or covered by good takes of parts."""
    transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    recorded = set()
    for line_index, clip_places in list_takes_by_dialog(transcripts, dialog_lines).items():
        good_part_spans = []
        for rush_path, row in clip_places:
            clip_marks = transcripts_by_path[rush_path].clip_marks[row]
            if clip_marks.link.part is None:
                good_part_spans = None  # a take of the whole dialog
                break
            if clip_marks.kind == TakeKind.GOOD:
                good_part_spans.append(clip_marks.link.part)
        if good_part_spans is None or _is_covered(good_part_spans, dialogs_by_index[line_index]):
            recorded.add(line_index)
    return recorded


def _is_covered(good_part_spans: list[tuple[int, int]], dialog_line: DialogLine) -> bool:
    word_count = len(normalize_words(dialog_line.text))
    coverage = get_configuration().rushes.matching.good_take_coverage
    return bool(word_count) and count_covered_words(good_part_spans) >= coverage * word_count
