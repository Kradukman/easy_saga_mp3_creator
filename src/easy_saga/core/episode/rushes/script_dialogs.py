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

    `speakers` stays out of the repr: the saved linking signatures are made of it (`linking_signature.py`), and the
    linking does not read it.
    """

    line_index: int
    speaker: str
    scene_title: str
    text: str
    speakers: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        if not self.speakers:
            object.__setattr__(self, "speakers", (self.speaker,))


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
            dialog_lines[-1] = replace(dialog_lines[-1], text=f"{dialog_lines[-1].text} {occurrence.text}")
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
