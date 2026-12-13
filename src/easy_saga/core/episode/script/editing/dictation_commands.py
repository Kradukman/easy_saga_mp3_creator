"""Livetyping: a dictated phrase read as script lines ("type Character Joe. type Dialog Hello guys").

"type" followed by a line type's spoken name (`LineTypeSpec.dictation_names`, English or French, accents and case
ignored) starts a line of that type; the words after it are its text. "type" followed by anything else is ordinary
words ("c'est mon type de fille"). Words said before any command continue the line being written.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from easy_saga.core.common.text_folding import split_words, split_words_with_spans
from easy_saga.core.episode.script.line_types import get_line_type, list_line_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType

DICTATION_KEYWORD = "type"
# Given to the speech model as earlier text: it then writes "type" and the line types' names as the user says them.
DICTATION_PROMPT = "Type Character Joe. Type Dialog Hello. Type Personnage Joe. Type dialogue Bonjour."
# Punctuation the speech model adds around a name ("Type personnage : Joe."): not part of a name line.
_NAME_PUNCTUATION = ".,;:!?…"
_LEADING_PUNCTUATION_PATTERN = re.compile(r"^[\s.,;:!?…]+")


@dataclass(frozen=True)
class DictatedLine:
    """A piece of a dictated phrase: a new line of `element_type`, or (None) words that continue the current line."""

    element_type: ScriptElementType | None
    text: str


def parse_dictation(phrase: str) -> list[DictatedLine]:
    """The lines a dictated phrase asks for, in order.

    "Hello. type Character Joe. type Dialog Hi guys" → [(None, "Hello."), (Character, "Joe"), (Dialog, "Hi guys")].
    A command said without words after it still starts its (empty) line.
    """
    phrase_words = split_words_with_spans(phrase)
    dictated_lines: list[DictatedLine] = []
    current_type: ScriptElementType | None = None
    text_start = 0
    word_index = 0
    while word_index < len(phrase_words):
        command = _match_command(phrase_words, word_index)
        if command is None:
            word_index += 1
            continue
        _add_line(dictated_lines, current_type, phrase[text_start : phrase_words[word_index][1]])
        current_type, word_index = command
        text_start = phrase_words[word_index - 1][2]  # after the piece holding the type's last word
    _add_line(dictated_lines, current_type, phrase[text_start:])
    return dictated_lines


def _match_command(phrase_words: list[tuple[str, int, int]], word_index: int) -> tuple[ScriptElementType, int] | None:
    """At "type <name>": the named type and the index of the word after the name, else None."""
    if phrase_words[word_index][0] != DICTATION_KEYWORD:
        return None
    following_words = tuple(word for word, _start, _end in phrase_words[word_index + 1 :])
    for name_words, element_type in _list_spoken_names():
        if following_words[: len(name_words)] == name_words:
            return element_type, word_index + 1 + len(name_words)
    return None


@lru_cache(maxsize=1)
def _list_spoken_names() -> tuple[tuple[tuple[str, ...], ScriptElementType], ...]:
    """Every spoken name as its folded words, the longest first ("sound design" is tried before "sound")."""
    spoken_names = []
    for element_type in list_line_types(lambda line_type: bool(line_type.dictation_names)):
        for dictation_name in get_line_type(element_type).dictation_names:
            spoken_names.append((tuple(split_words(dictation_name)), element_type))
    spoken_names.sort(key=lambda spoken_name: len(spoken_name[0]), reverse=True)
    return tuple(spoken_names)


def _add_line(dictated_lines: list[DictatedLine], element_type: ScriptElementType | None, text: str) -> None:
    """Add the words said for this line; words before any command are added only when there are some."""
    line_text = _LEADING_PUNCTUATION_PATTERN.sub("", text).strip()
    if element_type is None:
        if line_text:
            dictated_lines.append(DictatedLine(None, line_text))
        return
    if _is_name_line(element_type):
        line_text = line_text.strip(_NAME_PUNCTUATION).strip()
    dictated_lines.append(DictatedLine(element_type, line_text[:1].upper() + line_text[1:]))


def _is_name_line(element_type: ScriptElementType) -> bool:
    """A character, a scene heading or a place: a name, without the speech model's full stop."""
    line_type = get_line_type(element_type)
    return line_type.is_cue or line_type.is_scene_heading or line_type.is_place
