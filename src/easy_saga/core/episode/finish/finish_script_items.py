"""What the subtitles of the finished episode can show, read from the script in reading order.

Subtitles for deaf and hard-of-hearing listeners show more than the dialogs: who speaks, how ("Rémi: (cours
effectivement) Je cours !"), a character who only makes a sound ("Ossatueur: (Cri de victoire)"), and the sound design
("(explosion sourde)"). Each item is one of these, built from the script's typed lines:

- a speech (consecutive lines of the same character) with dialog → a DIALOG item: its spoken words are what the audio
  is compared with, its shown text keeps the speech's indications where the script has them;
- a speech with no dialog, only indications → a CHARACTER_SOUND item (a non-human character, a cry);
- a direction outside any speech: sound design, music or a place → SOUND_DESIGN; an acting indication → INDICATION.

A script with the names on their own lines gives the speaker to the direction lines after a speech too: the directions
on their own lines after the speech's last spoken line ("(bruit de pleins de chats)") are taken out of it.
"""

import difflib
import re
from dataclasses import dataclass
from enum import Enum

from easy_saga.core.common.text_folding import split_words, split_words_with_spans

from easy_saga.core.episode.script.analysis.script_line_markers import DIRECTION_ENCLOSURES
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import (
    LineSounds,
    get_line_type,
    list_direction_types,
    list_types_with,
)
from easy_saga.core.episode.script.script_overview import ScriptOccurrence, list_occurrences

# The brackets a script writes its directions in; a subtitle shows them all as "(…)".
_OPENING_BRACKETS = re.escape("".join(DIRECTION_ENCLOSURES))
_CLOSING_BRACKETS = re.escape("".join(DIRECTION_ENCLOSURES.values()))
_DIRECTION_BRACKETS_PATTERN = re.compile(rf"^\s*[{_OPENING_BRACKETS}]\s*(.*?)\s*[{_CLOSING_BRACKETS}]?\s*$", re.DOTALL)


class SubtitleKind(Enum):
    """What a subtitle shows: each kind can be left out of the SRT on its own."""

    DIALOG = "dialog"
    CHARACTER_SOUND = "character_sound"
    SOUND_DESIGN = "sound_design"
    INDICATION = "indication"


@dataclass(frozen=True)
class FinishScriptItem:
    """One thing of the script the subtitles can show.

    Attributes:
        order: Its place among the items (reading order, from 0).
        line_index, last_line_index: Its first and last script lines.
        kind: What it is.
        speaker: Who says it or makes the sound ("" for a sound of no one); several names joined by ", ".
        spoken_text: The words said (DIALOG only, "" otherwise): what the speech to text is compared with.
        shown_text: What the subtitle shows after the speaker's name: the dialog with its indications in
            parentheses, or the indication alone in parentheses.
        sound_text: The words of the sound to look for in the audio (CHARACTER_SOUND, SOUND_DESIGN, INDICATION),
            without brackets; "" for a dialog.
    """

    order: int
    line_index: int
    last_line_index: int
    kind: SubtitleKind
    speaker: str
    spoken_text: str
    shown_text: str
    sound_text: str = ""


def list_finish_items(analyzed_script: AnalyzedScript) -> tuple[FinishScriptItem, ...]:
    """The script's dialogs, character sounds, sound design and indications, in reading order."""
    shown_types = set(list_types_with(LineSounds.TAKES)) | set(list_direction_types())
    items: list[FinishScriptItem] = []
    speech: list[ScriptOccurrence] = []
    for occurrence in list_occurrences(analyzed_script, shown_types):
        if speech and _continues_speech(speech, occurrence):
            speech.append(occurrence)
            continue
        _add_speech_items(items, speech)
        speech = []
        if occurrence.speaker_names:
            speech = [occurrence]
        else:
            items.append(_build_direction_item(len(items), occurrence))
    _add_speech_items(items, speech)
    return tuple(items)


def build_part_text(item: FinishScriptItem, part: tuple[int, int]) -> str:
    """What a subtitle of a part of the item shows: the words of `part` (indexes of the spoken words) as `shown_text`
    writes them, with the indications inside the part (and those before it, for the first part)."""
    spoken_words = split_words(item.spoken_text)
    shown_words = split_words_with_spans(item.shown_text)
    matcher = difflib.SequenceMatcher(None, spoken_words, [word for word, _start, _end in shown_words], autojunk=False)
    shown_indexes: dict[int, int] = {}
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            shown_indexes[block.a + offset] = block.b + offset
    first_word, last_word = part
    if first_word not in shown_indexes or last_word not in shown_indexes:
        return item.shown_text
    start = 0 if first_word == 0 else shown_words[shown_indexes[first_word]][1]
    end = shown_words[shown_indexes[last_word]][2]
    return item.shown_text[start:end]


def show_in_parentheses(direction_text: str) -> str:
    """A direction as a subtitle shows it: "(…)", whatever brackets the script used ("<boum>" → "(boum)")."""
    return f"({remove_direction_brackets(direction_text)})"


def remove_direction_brackets(direction_text: str) -> str:
    """The words of a direction without its brackets ("[Cri de victoire]" → "Cri de victoire")."""
    bracket_match = _DIRECTION_BRACKETS_PATTERN.match(direction_text)
    return bracket_match.group(1).strip() if bracket_match else direction_text.strip()


def _add_speech_items(items: list[FinishScriptItem], speech: list[ScriptOccurrence]) -> None:
    """The speech's item, then its trailing directions' (none when it has no spoken line)."""
    if not speech:
        return
    spoken_line_indexes = [occurrence.line_index for occurrence in speech if _is_spoken(occurrence)]
    last_spoken_line_index = max(spoken_line_indexes, default=speech[-1].line_index)
    kept = [occurrence for occurrence in speech if occurrence.line_index <= last_spoken_line_index]
    items.append(_build_speech_item(len(items), kept))
    for occurrence in speech[len(kept) :]:
        items.append(_build_direction_item(len(items), occurrence))


def _continues_speech(speech: list[ScriptOccurrence], occurrence: ScriptOccurrence) -> bool:
    """The same characters, on the same line or the next one."""
    last_occurrence = speech[-1]
    is_next_line = occurrence.line_index <= last_occurrence.line_index + 1
    return is_next_line and occurrence.speaker_names == last_occurrence.speaker_names


def _build_speech_item(order: int, speech: list[ScriptOccurrence]) -> FinishScriptItem:
    spoken_parts = [occurrence.text.strip() for occurrence in speech if _is_spoken(occurrence)]
    shown_parts = [
        occurrence.text.strip() if _is_spoken(occurrence) else show_in_parentheses(occurrence.text)
        for occurrence in speech
    ]
    sound_parts = [remove_direction_brackets(occurrence.text) for occurrence in speech if not _is_spoken(occurrence)]
    return FinishScriptItem(
        order=order,
        line_index=speech[0].line_index,
        last_line_index=speech[-1].line_index,
        kind=SubtitleKind.DIALOG if spoken_parts else SubtitleKind.CHARACTER_SOUND,
        speaker=", ".join(speech[0].speaker_names),
        spoken_text=" ".join(spoken_parts),
        shown_text=" ".join(shown_parts),
        sound_text="" if spoken_parts else " ".join(sound_parts),
    )


def _build_direction_item(order: int, occurrence: ScriptOccurrence) -> FinishScriptItem:
    is_indication = get_line_type(occurrence.element_type).is_indication
    return FinishScriptItem(
        order=order,
        line_index=occurrence.line_index,
        last_line_index=occurrence.line_index,
        kind=SubtitleKind.INDICATION if is_indication else SubtitleKind.SOUND_DESIGN,
        speaker="",
        spoken_text="",
        shown_text=show_in_parentheses(occurrence.text),
        sound_text=remove_direction_brackets(occurrence.text),
    )


def _is_spoken(occurrence: ScriptOccurrence) -> bool:
    return get_line_type(occurrence.element_type).sounds is LineSounds.TAKES
