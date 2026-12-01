"""The script's dialogs as the rushes' clips are linked to them: one per speech (consecutive dialog lines of the
same character joined), in reading order."""

from dataclasses import dataclass, field, replace

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import list_line_types
from easy_saga.core.episode.script.script_overview import list_occurrences

_DIALOG_TYPES = set(list_line_types(lambda line_type: line_type.is_dialog))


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


def find_dialog_at(dialog_lines: tuple[DialogLine, ...], line_index: int) -> DialogLine | None:
    """The speech this script line is a part of, if any."""
    return next(
        (
            dialog_line
            for dialog_line in dialog_lines
            if dialog_line.line_index <= line_index <= dialog_line.last_line_index
        ),
        None,
    )


def find_dialog_in_speech(
    dialog_lines: tuple[DialogLine, ...], line_index: int, first_line_index: int, last_line_index: int
) -> DialogLine | None:
    """The dialog of a line of a speech (its first and last lines): the one the line is in; for the character line or
    an indication, the next one of the speech, else the previous one."""
    dialog_at_line = find_dialog_at(dialog_lines, line_index)
    if dialog_at_line is not None:
        return dialog_at_line  # it may have begun in the character's previous speech
    speech_dialogs = [
        dialog_line for dialog_line in dialog_lines if first_line_index <= dialog_line.line_index <= last_line_index
    ]
    next_dialogs = [dialog_line for dialog_line in speech_dialogs if dialog_line.line_index > line_index]
    if next_dialogs:
        return next_dialogs[0]
    return speech_dialogs[-1] if speech_dialogs else None
