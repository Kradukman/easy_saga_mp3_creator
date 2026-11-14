"""Decide whether a direction is sound design, music or an acting/stage indication.

Only direction text is checked here (standalone direction lines, or the inside of
"(…)" / "[…]"), never dialog: "Je remets le son" spoken by a character is dialog.
Keywords are French and English, as seen in real audio fiction scripts.
"""

import re

from easy_saga.core.script_analysis.script_element_type import ScriptElementType

# Keywords recognized anywhere in the direction text.
_SOUND_DESIGN_KEYWORDS_PATTERN = re.compile(
    r"\b(bruit\w*|sfx|fx|ambiances?|on entend|sound\w*|noises?|foley)\b", re.IGNORECASE
)
_MUSIC_KEYWORDS_PATTERN = re.compile(
    r"\b(musiques?|music|générique|generique|jingle|chansons?|song|theme|thème)\b", re.IGNORECASE
)
# "son" is also a French possessive ("son casque"): it counts only at the start ("Son de cloche").
_SOUND_DESIGN_START_PATTERN = re.compile(r"^\W*sons?\b", re.IGNORECASE)
# A short direction without keyword ("(Explosions)", "(Téléphone)") may well be a sound: flag it.
_MAX_WORDS_OF_SHORT_DIRECTION = 3
_ENCLOSING_CHARACTERS = "()[]{} \t"


def classify_direction_text(direction_text: str, is_standalone: bool = True) -> tuple[ScriptElementType, bool]:
    """Return the type of a direction and whether the decision is doubtful.

    The first keyword in the text wins; a direction mentioning both sound and
    music (e.g. "On entend des pas, musique de fin") is flagged as doubtful.
    A short standalone direction without keyword ("[porte]", "(Explosions)") is
    often an unlabelled sound effect: it is flagged as doubtful for review.
    Inside dialog, short directions ("(hurlant)") are normal acting indications.
    """
    inner_text = direction_text.strip(_ENCLOSING_CHARACTERS)
    sound_design_position = _find_sound_design_keyword(inner_text)
    music_match = _MUSIC_KEYWORDS_PATTERN.search(inner_text)
    music_position = music_match.start() if music_match else None
    has_both_kinds = sound_design_position is not None and music_position is not None
    if sound_design_position is not None and (music_position is None or sound_design_position <= music_position):
        return ScriptElementType.SOUND_DESIGN, has_both_kinds
    if music_position is not None:
        return ScriptElementType.MUSIC, has_both_kinds
    is_short_direction = len(inner_text.split()) <= _MAX_WORDS_OF_SHORT_DIRECTION
    return ScriptElementType.INDICATION, is_standalone and is_short_direction


def _find_sound_design_keyword(inner_text: str) -> int | None:
    """Return the position of the first sound design keyword, or None."""
    if _SOUND_DESIGN_START_PATTERN.match(inner_text):
        return 0
    keyword_match = _SOUND_DESIGN_KEYWORDS_PATTERN.search(inner_text)
    return keyword_match.start() if keyword_match else None
