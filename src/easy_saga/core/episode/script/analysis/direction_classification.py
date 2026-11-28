"""Decide whether a direction is sound design, music or an acting/stage indication.

Only direction text is checked here (standalone direction lines, or the inside of
"(…)" / "[…]"), never dialog: "Je remets le son" spoken by a character is dialog.
Keywords are French and English, as seen in real audio fiction scripts.

Without a keyword, the sound library's glossary (`core/application/sound_library/sound_glossary.py`: application-wide
data the script analysis reads) says what the direction's words are about: more sound words (objects, weapons,
vehicles, animals, sound actions: "(Frifritte tire)", "La porte s'ouvre", "(coup de marteau)") than voice and movement
words (what an actor does: "(baille)", "(grogne)", "(s'asseyent dans le canapé)") make it sound design, flagged doubtful
for the user to confirm;
music words alone make it music, doubtful. Only short directions (`_LONGEST_GLOSSARY_DIRECTION` words) are read
this way: a long one is a scene description or a dialog line taken for a direction, where a sound word proves little.

A direction found to be sound design that names a place of the glossary ("Ambiance taverne", "Bruitage de bar",
"Ambiance gare, train qui arrive", "[cours de récréation]") is a place and its ambience, with the same certainty.
Nothing else is typed a place: the user does it.
"""

import re

from easy_saga.core.application.sound_library.file_name_words import find_word_kinds
from easy_saga.core.application.sound_library.sound_glossary import WordKind
from easy_saga.core.episode.script.script_element_type import ScriptElementType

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
_LONGEST_GLOSSARY_DIRECTION = 6  # words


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
        return _place_if_named(ScriptElementType.SOUND_DESIGN, inner_text), has_both_kinds
    if music_position is not None:
        return ScriptElementType.MUSIC, has_both_kinds
    glossary_type = _classify_by_glossary(inner_text)
    if glossary_type is not None:
        return _place_if_named(glossary_type, inner_text), True  # no keyword: the user confirms
    is_short_direction = len(inner_text.split()) <= _MAX_WORDS_OF_SHORT_DIRECTION
    return ScriptElementType.INDICATION, is_standalone and is_short_direction


def _place_if_named(element_type: ScriptElementType, inner_text: str) -> ScriptElementType:
    """A sound-design direction naming a place is that place's ambience."""
    if element_type == ScriptElementType.SOUND_DESIGN and WordKind.PLACE in find_word_kinds(inner_text):
        return ScriptElementType.PLACE
    return element_type


def _classify_by_glossary(inner_text: str) -> ScriptElementType | None:
    """Sound design when the glossary finds more sound words than voice and movement words, music when only music
    words; else None (an indication)."""
    if len(inner_text.split()) > _LONGEST_GLOSSARY_DIRECTION:
        return None
    word_kinds = find_word_kinds(inner_text)
    sound_count = word_kinds.count(WordKind.SOUND) + word_kinds.count(WordKind.AMBIENCE)
    acting_count = word_kinds.count(WordKind.VOICE) + word_kinds.count(WordKind.MOVEMENT)
    if sound_count and sound_count > acting_count:
        return ScriptElementType.SOUND_DESIGN
    if WordKind.MUSIC in word_kinds and not sound_count:
        return ScriptElementType.MUSIC
    return None


def _find_sound_design_keyword(inner_text: str) -> int | None:
    """Return the position of the first sound design keyword, or None."""
    if _SOUND_DESIGN_START_PATTERN.match(inner_text):
        return 0
    keyword_match = _SOUND_DESIGN_KEYWORDS_PATTERN.search(inner_text)
    return keyword_match.start() if keyword_match else None
