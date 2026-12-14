"""The spoken cues that start a line in Livetyping, as the user set them in Settings ▸ Dictate.

Each language (English, French) has its own cues: Livetyping uses those of the language spoken, both when it is not
known yet. Each line type has its cues, several of them ("type character", "perso"); by default "type" and each of
its spoken names in that language (`LineTypeSpec.english_dictation_names`, `french_dictation_names`). A **speaker cue**
is said after a character's name and starts that character's dialog: "Joe says hello bastards" → Character "Joe",
Dialog "hello bastards". The name before it is a known character of the script, or (the user's choice) any word.
Kept as JSON in the app's settings (`ui/common/dictation_settings.py`); a broken or missing part gets its defaults.
Cues saved before they had a language are shared out: a default cue goes to its language, the user's own to both.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.script.line_types import LineTypeSpec, get_line_type, list_line_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType

DICTATION_KEYWORD = "type"
DICTATION_LANGUAGES = (ENGLISH, FRENCH)
DEFAULT_SPEAKER_CUES = {ENGLISH: ("says",), FRENCH: ("dit",)}
_CUE_SEPARATOR = ","
_LANGUAGES_KEY, _CUES_KEY, _SPEAKER_CUES_KEY, _ANY_NAME_KEY = "languages", "cues", "speaker_cues", "is_any_name_speaker"


@dataclass(frozen=True)
class LanguageCues:
    """The cues of one language: those of every dictated line type, and the speaker cues.

    Attributes:
        cues_by_type: The cues of each line type that can be dictated (an empty tuple: never started by voice).
        speaker_cues: Said after a character's name, they start that character's dialog.
    """

    cues_by_type: Mapping[ScriptElementType, tuple[str, ...]] = field(default_factory=dict)
    speaker_cues: tuple[str, ...] = ()

    def list_cues(self, element_type: ScriptElementType) -> tuple[str, ...]:
        """The cues of that line type."""
        return self.cues_by_type.get(element_type, ())


@dataclass(frozen=True)
class DictationCues:
    """The cues of each language, and which names may come before a speaker cue.

    Attributes:
        cues_by_language: The cues of English and French (ENGLISH, FRENCH); a missing language has none.
        is_any_name_speaker: True: any word before a speaker cue is a name ("she says" too); False: only the script's
            characters.
    """

    cues_by_language: Mapping[str, LanguageCues] = field(default_factory=dict)
    is_any_name_speaker: bool = False

    def get_language_cues(self, language: str | None) -> LanguageCues:
        """The cues of that language; None (the language is not known yet): those of every language."""
        if language is not None:
            return self.cues_by_language.get(language, LanguageCues())
        every_language = [self.get_language_cues(each_language) for each_language in DICTATION_LANGUAGES]
        return LanguageCues(
            {
                element_type: _merge(cues.list_cues(element_type) for cues in every_language)
                for element_type in list_dictated_types()
            },
            _merge(cues.speaker_cues for cues in every_language),
        )


def list_dictated_types() -> tuple[ScriptElementType, ...]:
    """The line types that can be started by voice: those with spoken names, in the catalog's order."""
    return list_line_types(
        lambda line_type: bool(line_type.english_dictation_names or line_type.french_dictation_names)
    )


def build_default_cues(element_type: ScriptElementType, language: str) -> tuple[str, ...]:
    """ "type character" (English), "type personnage" (French): the keyword and each spoken name of the type."""
    spoken_names = _list_spoken_names(get_line_type(element_type), language)
    return tuple(f"{DICTATION_KEYWORD} {spoken_name}" for spoken_name in spoken_names)


def build_default_language_cues(language: str) -> LanguageCues:
    """A language's cues as shipped: "type <name>" for every type, "says" / "dit" after a known character."""
    return LanguageCues(
        {element_type: build_default_cues(element_type, language) for element_type in list_dictated_types()},
        DEFAULT_SPEAKER_CUES[language],
    )


def build_default_dictation_cues() -> DictationCues:
    """The cues as shipped, in every language."""
    return DictationCues({language: build_default_language_cues(language) for language in DICTATION_LANGUAGES})


def split_cue_text(cue_text: str) -> tuple[str, ...]:
    """ "perso, type character" → ("perso", "type character"): the cues typed in a cell, without empty ones."""
    return tuple(dict.fromkeys(cue.strip() for cue in cue_text.split(_CUE_SEPARATOR) if cue.strip()))


def join_cues(cues: tuple[str, ...]) -> str:
    """The cues as one cell's text."""
    return f"{_CUE_SEPARATOR} ".join(cues)


def dictation_cues_to_json(dictation_cues: DictationCues) -> str:
    """The cues as JSON text (the line types by their saved value)."""
    return json.dumps(
        {
            _LANGUAGES_KEY: {
                language: {
                    _CUES_KEY: {
                        element_type.value: list(cues) for element_type, cues in language_cues.cues_by_type.items()
                    },
                    _SPEAKER_CUES_KEY: list(language_cues.speaker_cues),
                }
                for language, language_cues in dictation_cues.cues_by_language.items()
            },
            _ANY_NAME_KEY: dictation_cues.is_any_name_speaker,
        },
        ensure_ascii=False,
    )


def dictation_cues_from_json(json_text: str) -> DictationCues:
    """The cues saved by `dictation_cues_to_json` (or before they had a language); what is missing or unreadable gets
    its defaults."""
    try:
        saved = json.loads(json_text) if json_text else {}
    except json.JSONDecodeError:
        return build_default_dictation_cues()
    if not isinstance(saved, dict):
        return build_default_dictation_cues()
    if _LANGUAGES_KEY not in saved and _CUES_KEY in saved:
        cues_by_language = _share_out_old_cues(saved)
    else:
        saved_languages = saved.get(_LANGUAGES_KEY) if isinstance(saved.get(_LANGUAGES_KEY), dict) else {}
        cues_by_language = {
            language: _read_language_cues(saved_languages.get(language), language) for language in DICTATION_LANGUAGES
        }
    return DictationCues(cues_by_language, saved.get(_ANY_NAME_KEY) is True)


def _read_language_cues(saved_language: object, language: str) -> LanguageCues:
    """A language's saved cues; what is missing gets that language's defaults."""
    defaults = build_default_language_cues(language)
    if not isinstance(saved_language, dict):
        return defaults
    saved_cues = saved_language.get(_CUES_KEY) if isinstance(saved_language.get(_CUES_KEY), dict) else {}
    return LanguageCues(
        {
            element_type: _read_cue_list(saved_cues.get(element_type.value), defaults.list_cues(element_type))
            for element_type in list_dictated_types()
        },
        _read_cue_list(saved_language.get(_SPEAKER_CUES_KEY), defaults.speaker_cues),
    )


def _share_out_old_cues(saved: dict) -> dict[str, LanguageCues]:
    """Cues saved in one list per type (before they had a language): each to the languages it belongs to."""
    saved_cues = saved.get(_CUES_KEY) if isinstance(saved.get(_CUES_KEY), dict) else {}
    defaults = build_default_dictation_cues()
    cues_by_language = {}
    for language in DICTATION_LANGUAGES:
        language_defaults = defaults.get_language_cues(language)
        cues_by_type = {
            element_type: _keep_language_cues(
                saved_cues.get(element_type.value), language_defaults.list_cues(element_type), defaults, element_type
            )
            for element_type in list_dictated_types()
        }
        speaker_cues = _keep_language_cues(saved.get(_SPEAKER_CUES_KEY), language_defaults.speaker_cues, defaults)
        cues_by_language[language] = LanguageCues(cues_by_type, speaker_cues)
    return cues_by_language


def _keep_language_cues(
    saved_value: object,
    language_defaults: tuple[str, ...],
    defaults: DictationCues,
    element_type: ScriptElementType | None = None,
) -> tuple[str, ...]:
    """The old cues that belong to a language: its default cues (spelt as its defaults: "type scene" → "type scène"
    in French), and the user's own cues (a default of no language), which go to every language."""
    if not _is_cue_list(saved_value):
        return language_defaults
    old_cues = _read_cue_list(saved_value, ())
    language_spellings = {tuple(split_words(cue)): cue for cue in language_defaults}
    every_default = {
        tuple(split_words(cue))
        for language in DICTATION_LANGUAGES
        for cue in (
            defaults.get_language_cues(language).list_cues(element_type)
            if element_type is not None
            else defaults.get_language_cues(language).speaker_cues
        )
    }
    kept_cues = []
    for cue in old_cues:
        folded_cue = tuple(split_words(cue))
        if folded_cue in language_spellings:
            kept_cues.append(language_spellings[folded_cue])
        elif folded_cue not in every_default:
            kept_cues.append(cue)
    return tuple(dict.fromkeys(kept_cues))


def _read_cue_list(saved_value: object, default_cues: tuple[str, ...]) -> tuple[str, ...]:
    """A saved list of cues (an empty one is kept: the user removed them all), else the defaults."""
    if not _is_cue_list(saved_value):
        return default_cues
    return tuple(cue.strip() for cue in saved_value if cue.strip())


def _is_cue_list(saved_value: object) -> bool:
    return isinstance(saved_value, list) and all(isinstance(cue, str) for cue in saved_value)


def _list_spoken_names(line_type: LineTypeSpec, language: str) -> tuple[str, ...]:
    return line_type.french_dictation_names if language == FRENCH else line_type.english_dictation_names


def _merge(cue_lists: Iterable[tuple[str, ...]]) -> tuple[str, ...]:
    """The cues of several lists, in order, each once."""
    return tuple(dict.fromkeys(cue for cues in cue_lists for cue in cues))
