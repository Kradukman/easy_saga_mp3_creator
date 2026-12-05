"""The script's dialogs as the rushes' clips are linked to them: one per speech (consecutive dialog lines of the
same character joined), in reading order."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import LineSounds, list_types_with
from easy_saga.core.episode.script.script_overview import list_occurrences
from easy_saga.core.episode.script.script_structure import Speech

_DIALOG_TYPES = set(list_types_with(LineSounds.TAKES))


@dataclass(frozen=True)
class DialogLine:
    """One speech of the script: consecutive dialog lines of the same character.

    Attributes:
        line_index: Its first script line (what a clip's link keeps).
        speaker: Who says it (the names joined when there are several).
        scene_title: Its scene ("" before the first one).
        text: Everything said, the lines joined by a space.
        speakers: The characters who say it: several only where the user said so (a split, a group line).

        last_line_index: Its last script line.

    `speakers` and `last_line_index` stay out of the repr: the saved linking signatures are made of it
    (`linking_signature.py`), and the linking does not read them.
    """

    line_index: int
    speaker: str
    scene_title: str
    text: str
    speakers: tuple[str, ...] = field(default=(), repr=False)
    last_line_index: int = field(default=-1, repr=False)

    def __post_init__(self) -> None:
        if not self.speakers:
            object.__setattr__(self, "speakers", (self.speaker,))
        if self.last_line_index < 0:
            object.__setattr__(self, "last_line_index", self.line_index)


def list_dialog_lines(analyzed_script: AnalyzedScript) -> tuple[DialogLine, ...]:
    """The script's speeches, in reading order."""
    dialog_lines: list[DialogLine] = []
    last_line_index = -2
    for occurrence in list_occurrences(analyzed_script, _DIALOG_TYPES):
        continues_speech = (
            dialog_lines
            and occurrence.line_index == last_line_index + 1
            and occurrence.speaker_name == dialog_lines[-1].speaker
        )
        is_same_line = bool(dialog_lines) and occurrence.line_index == last_line_index
        if continues_speech or is_same_line:
            dialog_lines[-1] = replace(
                dialog_lines[-1],
                text=f"{dialog_lines[-1].text} {occurrence.text}",
                last_line_index=occurrence.line_index,
            )
        else:
            dialog_lines.append(
                DialogLine(
                    occurrence.line_index,
                    occurrence.speaker_name,
                    occurrence.scene_title,
                    occurrence.text,
                    occurrence.speaker_names,
                )
            )
        last_line_index = occurrence.line_index
    return tuple(dialog_lines)


def find_dialogs_at(dialog_lines: tuple[DialogLine, ...], line_indexes: Iterable[int]) -> tuple[DialogLine, ...]:
    """The speeches these script lines are a part of, in script order."""
    line_indexes = set(line_indexes)
    return tuple(
        dialog_line
        for dialog_line in dialog_lines
        if not line_indexes.isdisjoint(range(dialog_line.line_index, dialog_line.last_line_index + 1))
    )


def find_dialog_in_speech(
    dialog_lines: tuple[DialogLine, ...], line_index: int, first_line_index: int, last_line_index: int
) -> DialogLine | None:
    """The dialog of a character line or an indication of a speech (its first and last lines): the next one of the
    speech, else the previous one."""
    speech_dialogs = [
        dialog_line for dialog_line in dialog_lines if first_line_index <= dialog_line.line_index <= last_line_index
    ]
    next_dialogs = [dialog_line for dialog_line in speech_dialogs if dialog_line.line_index > line_index]
    if next_dialogs:
        return next_dialogs[0]
    return speech_dialogs[-1] if speech_dialogs else None


def find_dialogs_of_speeches(
    dialog_lines: tuple[DialogLine, ...],
    line_indexes: Iterable[int],
    find_speech_at: Callable[[int], Speech | None],
) -> tuple[DialogLine, ...]:
    """The dialog of each speech these lines are in (a character's line, an indication: `find_dialog_in_speech`), in
    the lines' order, each once; a line outside any speech gives none."""
    found = []
    for line_index in line_indexes:
        speech = find_speech_at(line_index)
        if speech is not None:
            found.append(
                find_dialog_in_speech(dialog_lines, line_index, speech.first_line_index, speech.last_line_index)
            )
    return tuple(dict.fromkeys(dialog_line for dialog_line in found if dialog_line is not None))
