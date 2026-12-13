"""The spoken cues that start a line in Livetyping, as the user set them in Settings ▸ Dictate.

Each line type has its cues, several of them ("type character", "type personnage", "perso"); by default "type" and
each of its spoken names (`LineTypeSpec.dictation_names`, English and French). A **speaker cue** is said after a
character's name and starts that character's dialog: "Joe says hello bastards" → Character "Joe", Dialog "hello
bastards". The name before it is a known character of the script, or (the user's choice) any word.
Kept as JSON in the app's settings (`ui/common/dictation_settings.py`); a broken or missing part gets its defaults.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field

from easy_saga.core.episode.script.line_types import get_line_type, list_line_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType

DICTATION_KEYWORD = "type"
DEFAULT_SPEAKER_CUES = ("says", "dit")
_CUE_SEPARATOR = ","
_CUES_KEY, _SPEAKER_CUES_KEY, _ANY_NAME_KEY = "cues", "speaker_cues", "is_any_name_speaker"


@dataclass(frozen=True)
class DictationCues:
    """The cues of every dictated line type, the speaker cues, and which names may come before a speaker cue.

    Attributes:
        cues_by_type: The cues of each line type that can be dictated (an empty tuple: never started by voice).
        speaker_cues: Said after a character's name, they start that character's dialog.
        is_any_name_speaker: True: any word before a speaker cue is a name ("she says" too); False: only the script's
            characters.
    """

    cues_by_type: Mapping[ScriptElementType, tuple[str, ...]] = field(default_factory=dict)
    speaker_cues: tuple[str, ...] = DEFAULT_SPEAKER_CUES
    is_any_name_speaker: bool = False

    def list_cues(self, element_type: ScriptElementType) -> tuple[str, ...]:
        """The cues of that line type."""
        return self.cues_by_type.get(element_type, ())


def list_dictated_types() -> tuple[ScriptElementType, ...]:
    """The line types that can be started by voice: those with spoken names, in the catalog's order."""
    return list_line_types(lambda line_type: bool(line_type.dictation_names))


def build_default_cues(element_type: ScriptElementType) -> tuple[str, ...]:
    """ "type character", "type personnage"…: the keyword and each spoken name of the type."""
    return tuple(f"{DICTATION_KEYWORD} {spoken_name}" for spoken_name in get_line_type(element_type).dictation_names)


def build_default_dictation_cues() -> DictationCues:
    """The cues as shipped: "type <name>" for every type, "says" / "dit" after a known character."""
    return DictationCues({element_type: build_default_cues(element_type) for element_type in list_dictated_types()})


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
            _CUES_KEY: {element_type.value: list(cues) for element_type, cues in dictation_cues.cues_by_type.items()},
            _SPEAKER_CUES_KEY: list(dictation_cues.speaker_cues),
            _ANY_NAME_KEY: dictation_cues.is_any_name_speaker,
        },
        ensure_ascii=False,
    )


def dictation_cues_from_json(json_text: str) -> DictationCues:
    """The cues saved by `dictation_cues_to_json`; what is missing or unreadable gets its defaults."""
    defaults = build_default_dictation_cues()
    try:
        saved = json.loads(json_text) if json_text else {}
    except json.JSONDecodeError:
        return defaults
    if not isinstance(saved, dict):
        return defaults
    saved_cues = saved.get(_CUES_KEY) if isinstance(saved.get(_CUES_KEY), dict) else {}
    cues_by_type = {
        element_type: _read_cue_list(saved_cues.get(element_type.value), defaults.list_cues(element_type))
        for element_type in list_dictated_types()
    }
    return DictationCues(
        cues_by_type,
        _read_cue_list(saved.get(_SPEAKER_CUES_KEY), defaults.speaker_cues),
        saved.get(_ANY_NAME_KEY) is True,
    )


def _read_cue_list(saved_value: object, default_cues: tuple[str, ...]) -> tuple[str, ...]:
    """A saved list of cues (an empty one is kept: the user removed them all), else the defaults."""
    if not isinstance(saved_value, list) or not all(isinstance(cue, str) for cue in saved_value):
        return default_cues
    return tuple(cue.strip() for cue in saved_value if cue.strip())
