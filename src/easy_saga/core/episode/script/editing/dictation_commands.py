"""Livetyping: a dictated phrase read as script lines, with the user's cues (`dictation_cues.py`).

Only the cues of the language spoken are used (those of every language while it is not known): "type personnage" stays
words in English. A line type's cue starts a line of that type; the words after it are its text ("type Character Joe",
"Perso Joe"). A speaker cue said after a character's name starts that character's dialog ("Joe says hello bastards" →
Character "Joe", Dialog "hello bastards"); the name is a known character of the script, or any word when the user chose
so. Cues are matched anywhere in the phrase, accents and case ignored, the longest first. A cue's word said otherwise
stays ordinary words ("c'est mon type de fille"). Words said before any cue continue the line being written.
"""

import re
from dataclasses import dataclass

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.text_folding import split_words, split_words_with_spans
from easy_saga.core.episode.script.editing.dictation_cues import DictationCues, build_default_dictation_cues
from easy_saga.core.episode.script.line_types import BETWEEN_SPEECHES_TYPE, SPEECH_TYPE, get_line_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType

# Punctuation the speech model adds around a name ("Type personnage : Joe."): not part of a name line.
_NAME_PUNCTUATION = ".,;:!?…"
_LEADING_PUNCTUATION_PATTERN = re.compile(r"^[\s.,;:!?…]+")
_EXAMPLE_NAME = "Joe"

FoldedWords = tuple[str, ...]
PhraseWords = list[tuple[str, int, int]]  # folded word, start and end in the phrase


@dataclass(frozen=True)
class DictatedLine:
    """A piece of a dictated phrase: a new line of `element_type`, or (None) words that continue the current line."""

    element_type: ScriptElementType | None
    text: str


@dataclass(frozen=True)
class _Command:
    """A cue found in the phrase: from word `first_word` to before `after_word`; the lines it starts."""

    first_word: int
    after_word: int
    name_line: DictatedLine | None  # the character's line a speaker cue starts first
    element_type: ScriptElementType  # the type of the line its words go to


class _CueMatcher:
    """The cues as folded words, ready to be found in a phrase."""

    def __init__(self, dictation_cues: DictationCues, language: str | None, character_names: tuple[str, ...]) -> None:
        language_cues = dictation_cues.get_language_cues(language)
        type_cues = [
            (tuple(split_words(cue)), element_type)
            for element_type, cues in language_cues.cues_by_type.items()
            for cue in cues
        ]
        self.type_cues = sorted((cue for cue in type_cues if cue[0]), key=lambda cue: len(cue[0]), reverse=True)
        self.speaker_cues = sorted(
            (words for words in (tuple(split_words(cue)) for cue in language_cues.speaker_cues) if words),
            key=len,
            reverse=True,
        )
        names = {tuple(split_words(name)): name for name in character_names}
        self.names = sorted(((words, name) for words, name in names.items() if words), key=lambda n: -len(n[0]))
        self.is_any_name_speaker = dictation_cues.is_any_name_speaker


def parse_dictation(
    phrase: str,
    dictation_cues: DictationCues | None = None,
    character_names: tuple[str, ...] = (),
    language: str | None = None,
) -> list[DictatedLine]:
    """The lines a dictated phrase asks for, in order (default cues when `dictation_cues` is None), with the cues of
    `language` (None: of every language).

    "Hello. type Character Joe. type Dialog Hi guys" → [(None, "Hello."), (Character, "Joe"), (Dialog, "Hi guys")].
    A cue said without words after it still starts its (empty) line.
    """
    cue_matcher = _CueMatcher(dictation_cues or build_default_dictation_cues(), language, character_names)
    phrase_words = split_words_with_spans(phrase)
    dictated_lines: list[DictatedLine] = []
    current_type: ScriptElementType | None = None
    text_start, text_first_word, word_index = 0, 0, 0
    while word_index < len(phrase_words):
        command = _match_command(phrase, phrase_words, word_index, text_first_word, cue_matcher)
        if command is None:
            word_index += 1
            continue
        _add_line(dictated_lines, current_type, phrase[text_start : phrase_words[command.first_word][1]])
        if command.name_line is not None:
            dictated_lines.append(command.name_line)
        current_type, word_index = command.element_type, command.after_word
        text_start, text_first_word = phrase_words[word_index - 1][2], word_index  # after the cue's last word
    _add_line(dictated_lines, current_type, phrase[text_start:])
    return dictated_lines


def build_dictation_prompt(
    dictation_cues: DictationCues, character_names: tuple[str, ...], language: str | None = None
) -> str:
    """Earlier text given to the speech model: it then writes the user's cues of `language` (None: of every
    language) and the characters' names as here.

    Measured: with the names, "Type personnage Joe" is heard (else "Type personnage de show"), "Kévin" (else "Kevin").
    """
    example_name = character_names[0] if character_names else _EXAMPLE_NAME
    language_cues = dictation_cues.get_language_cues(language)
    examples = [
        f"{cues[0][:1].upper()}{cues[0][1:]} {example_name}." for cues in language_cues.cues_by_type.values() if cues
    ]
    examples += [f"{example_name} {speaker_cue}…" for speaker_cue in language_cues.speaker_cues[:1]]
    return " ".join(examples + [build_names_prompt(character_names)]).strip()


def build_names_prompt(character_names: tuple[str, ...]) -> str:
    """The characters' names as earlier text for the speech model, so it spells them as the script does."""
    if not character_names:
        return ""
    largest_names_told = get_configuration().dictation.correction.largest_names_told
    return ", ".join(character_names[:largest_names_told]) + "."


def _match_command(
    phrase: str, phrase_words: PhraseWords, word_index: int, text_first_word: int, cue_matcher: _CueMatcher
) -> _Command | None:
    """The cue at `word_index`: a line type's (its words from there), or a speaker cue (a name just before it)."""
    following_words = tuple(word for word, _start, _end in phrase_words[word_index:])
    for cue_words, element_type in cue_matcher.type_cues:
        if following_words[: len(cue_words)] == cue_words:
            return _Command(word_index, word_index + len(cue_words), None, element_type)
    for cue_words in cue_matcher.speaker_cues:
        if following_words[: len(cue_words)] != cue_words:
            continue
        name_match = _match_name_before(phrase, phrase_words, word_index, text_first_word, cue_matcher)
        if name_match is not None:
            name_first_word, name = name_match
            name_line = DictatedLine(BETWEEN_SPEECHES_TYPE, name)
            return _Command(name_first_word, word_index + len(cue_words), name_line, SPEECH_TYPE)
    return None


def _match_name_before(
    phrase: str, phrase_words: PhraseWords, cue_word: int, text_first_word: int, cue_matcher: _CueMatcher
) -> tuple[int, str] | None:
    """(the name's first word, the name as the script spells it) just before the speaker cue, else None."""
    words_before = tuple(word for word, _start, _end in phrase_words[text_first_word:cue_word])
    for name_words, name in cue_matcher.names:
        if len(name_words) <= len(words_before) and words_before[len(words_before) - len(name_words) :] == name_words:
            return cue_word - len(name_words), name
    if cue_matcher.is_any_name_speaker and words_before:
        _word, start, end = phrase_words[cue_word - 1]
        heard_name = phrase[start:end].strip(_NAME_PUNCTUATION)
        return cue_word - 1, heard_name[:1].upper() + heard_name[1:]
    return None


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
