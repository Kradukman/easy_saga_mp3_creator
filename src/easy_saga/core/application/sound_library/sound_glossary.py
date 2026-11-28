"""French words of sound design (file names, the script's sound-design lines), in English: the language CLAP and
AudioSet understand.

The built-in glossary is a data file, `sound_glossary_fr_en.tsv` (about 1,500 entries by section: places and
ambiences, movement and body, actions, objects, materials, nature, animals, vehicles and aviation, weapons, machines
and science fiction, qualities, music). One entry per line, "french<TAB>english<TAB>kind"; "# Section" lines and blank
lines are ignored. Keys are lower case, without accents, with spaces between words ("machine a cafe", "coup de feu",
"saut dans l hyperespace"): a key of several words is matched before its single words. An empty English value drops
the word ("bruit", "son": they say nothing alone). Ambiguous words take their sound-design meaning (tirer = shoot,
course = running, bureau = office).

A word not found as written is looked up through its French forms (`french_word_forms`): plural, feminine, and
conjugated verbs back to the infinitive ("courent" → courir, "décolle" → décoller, "fermées" → fermer).
The user adds or replaces words with lines "word = english words" (Tools ▸ Sound analysis…).

The kind says what the word is about (`WordKind`), so a script's direction can be told a sound or not
(`direction_classification.py`): `sound` (a sound effect: objects, weapons, vehicles, machines, nature, animals, sound
actions, foley like footsteps), `voice` (what an actor does with the voice: rire, crier, bâiller, chuchoter), `action`
(an act that is no sound by itself: fermer, porter, attraper; acts that are sounds are `sound`: claquer, toquer,
casser), `movement` (acting moves: courir, arriver, s'asseoir), `ambience` (ambiance, atmo, foule, bruit de fond: a
sound that fills a place), `place` (taverne, couloir, bar: a place), `quality` (loin, fort, métal), `music`,
`generic` (says nothing about a sound: gros plan, bruit).

`GENERIC_WORDS` are words of file and folder names that say nothing about the sound (bruitages, sfx, take, final…).
"""

import unicodedata
from enum import Enum
from functools import lru_cache
from pathlib import Path


class WordKind(Enum):
    SOUND = "sound"
    AMBIENCE = "ambience"
    VOICE = "voice"
    ACTION = "action"
    MOVEMENT = "movement"
    PLACE = "place"
    QUALITY = "quality"
    MUSIC = "music"
    GENERIC = "generic"


BUILT_IN_GLOSSARY_PATH = Path(__file__).with_name("sound_glossary_fr_en.tsv")
# French endings and what they may come from, tried in this order after the word as written: plural and feminine,
# then participles and conjugated verbs back to their infinitive (-er, -ir, -re verbs).
_FRENCH_ENDINGS = (
    ("eaux", ("eau",)),
    ("aux", ("al",)),
    ("s", ("",)),
    ("x", ("",)),
    ("es", ("e", "")),
    ("e", ("",)),
    ("ees", ("er",)),
    ("ee", ("er",)),
    ("es", ("er",)),
    ("e", ("er",)),
    ("issent", ("ir",)),
    ("issant", ("ir",)),
    ("issait", ("ir",)),
    ("ent", ("er", "ir", "re")),
    ("ons", ("er", "ir", "re")),
    ("ez", ("er", "ir", "re")),
    ("aient", ("er", "ir", "re")),
    ("ait", ("er", "ir", "re")),
    ("ais", ("er", "ir", "re")),
    ("ant", ("er", "ir", "re")),
    ("it", ("ir",)),
    ("is", ("ir",)),
    ("i", ("ir",)),
)
_SHORTEST_STEM = 3  # "pas" is not "pa" + s


@lru_cache(maxsize=1)
def load_built_in_glossary() -> dict[str, str]:
    """The built-in glossary, French → English (read once from its data file)."""
    return {french: english for french, (english, _kind) in _read_glossary_file().items()}


@lru_cache(maxsize=1)
def load_glossary_kinds() -> dict[str, WordKind]:
    """What each built-in entry is about (`WordKind`)."""
    return {french: kind for french, (_english, kind) in _read_glossary_file().items()}


@lru_cache(maxsize=1)
def _read_glossary_file() -> dict[str, tuple[str, WordKind]]:
    entries = {}
    for line in BUILT_IN_GLOSSARY_PATH.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            french, english, kind = line.split("\t")
            entries[french] = (english.strip(), WordKind(kind))
    return entries


def french_word_forms(word: str) -> list[str]:
    """The word as written, then what it may be a form of (singular, masculine, infinitive), most likely first."""
    forms = [word]
    for ending, replacements in _FRENCH_ENDINGS:
        stem = word.removesuffix(ending)
        if stem != word and len(stem) >= _SHORTEST_STEM:
            forms.extend(stem + replacement for replacement in replacements)
    return list(dict.fromkeys(forms))


GENERIC_WORDS = frozenset(
    {
        "bruitage", "bruitages", "son", "sons", "sound", "sounds", "sfx", "fx", "effet", "effets", "effect",
        "effects", "divers", "misc", "various", "other", "autre", "autres", "audio", "track", "piste", "take",
        "prise", "version", "final", "finale", "new", "nouveau", "copy", "copie", "edit", "mix", "master",
        "stereo", "mono", "left", "right", "gauche", "droite", "test", "temp", "tmp", "untitled", "sans titre",
        "the", "and", "with", "les", "des", "une", "aux", "pour", "avec", "sur", "sous", "dans", "par", "great",
        "good", "bad", "exact", "need", "job", "nojob", "nofun", "fun", "starv", "relig", "library", "folder",
        "file", "fichier", "dossier", "export", "render", "bounce", "wav", "aif", "aiff", "mp3", "flac", "ogg",
        "wavs", "soundfx", "sounds", "samples", "sample",
    }
)  # fmt: skip


def fold_accents(text: str) -> str:
    """ "Fenêtre" → "Fenetre", "cœur" → "coeur": file names are written with or without accents."""
    text = text.replace("œ", "oe").replace("Œ", "Oe").replace("æ", "ae").replace("Æ", "Ae")
    return "".join(
        character for character in unicodedata.normalize("NFD", text) if unicodedata.category(character) != "Mn"
    )


def parse_user_glossary(glossary_text: str) -> dict[str, str]:
    """The user's lines "word = english words" (blank lines and lines without "=" are ignored)."""
    user_glossary = {}
    for line in glossary_text.splitlines():
        word, separator, english_words = line.partition("=")
        if separator and word.strip() and english_words.strip():
            user_glossary[fold_accents(word.strip().lower())] = english_words.strip()
    return user_glossary
