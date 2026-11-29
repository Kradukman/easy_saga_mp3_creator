"""What a sound's file name says, in English: "pas_neige_01.aif" in folder "neige" → footsteps, snow.

The words come from the file name first, then from the folders between the library folder and the file (closest
first). A name is cut at anything that is not a letter (`_ - .`, digits, spaces) and between a lower and an upper case
letter ("doorSlam"); accents are folded. Each piece is looked up:
- in the glossary (`sound_glossary.py`, plus the user's words), several pieces together first ("machine a cafe"),
  a single piece also through its French forms ("courent" → courir, "fermees" → fermer); an entry with no English
  ("bruit") drops the piece;
  but when neither the file name nor its folders show a French sign (a glossary word that is not English, or several
  glossary pieces together), an English word keeps its English meaning ("FORT3" is a fort, not "loud"; in
  "pas_neige" "neige" is French: "pas" means footsteps);
- else kept when it is an English word of at least 3 letters (pyspellchecker's English list);
- else, a word of at least `_SHORTEST_MISSPELLED_WORD` letters that is no real French word (pyspellchecker's French
  list) and is one letter away from a glossary entry is read as that entry ("decolage" → décollage): script
  directions and file names have typos; a real word the glossary lacks is not "corrected" ("trappe" is no "frappe");
- else dropped: a word in another language the glossary does not know, an abbreviation, a code ("xd3434").
Generic words (bruitages, sfx, take, final…) are dropped. A name with no word left means nothing: audio only.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from spellchecker import SpellChecker

from easy_saga.core.common.text_folding import fold_accents
from easy_saga.core.application.sound_library.sound_glossary import (
    GENERIC_WORDS,
    WordKind,
    french_word_forms,
    load_built_in_glossary,
    load_glossary_kinds,
)

_SHORTEST_ENGLISH_WORD = 3
_SHORTEST_MISSPELLED_WORD = 6  # shorter words are too often one letter away from another real word
_PIECE_SEPARATOR = re.compile(r"[^A-Za-z]+|(?<=[a-z])(?=[A-Z])")


@dataclass(frozen=True)
class NameWords:
    """The English words of a sound's name.

    Attributes:
        words: Every word, the file name's first, then its folders' (each once).
        phrase: The file name's words as one text ("footsteps snow"), what CLAP compares with the sound; "" if none.
    """

    words: tuple[str, ...]
    phrase: str

    def is_meaningful(self) -> bool:
        return bool(self.words)


def get_name_words(sound_path: Path, library_folder: Path, user_glossary: dict[str, str]) -> NameWords:
    """The English words of the file name and of its folders below `library_folder`."""
    glossary = _merge_glossaries(tuple(sorted(user_glossary.items())))
    folder_names = (
        sound_path.parent.relative_to(library_folder).parts if sound_path.is_relative_to(library_folder) else ()
    )
    name_pieces = [_cut_pieces(name) for name in (sound_path.stem, *reversed(folder_names))]
    is_french = any(_has_french_sign(pieces, glossary) for pieces in name_pieces)
    file_words = _translate_pieces(name_pieces[0], glossary, is_french)
    folder_words = [word for pieces in name_pieces[1:] for word in _translate_pieces(pieces, glossary, is_french)]
    return NameWords(tuple(dict.fromkeys([*file_words, *folder_words])), " ".join(dict.fromkeys(file_words)))


def get_text_words(french_text: str, user_glossary: dict[str, str]) -> tuple[str, ...]:
    """The English words of a French text, e.g. a sound-design line of the script ("bruit : pas, échelle" → footsteps,
    ladder): read as French, so a word that is also English takes its French meaning ("porte" → door)."""
    glossary = _merge_glossaries(tuple(sorted(user_glossary.items())))
    return tuple(dict.fromkeys(_translate_pieces(_cut_pieces(french_text), glossary, is_french=True)))


def find_word_kinds(french_text: str) -> list[WordKind]:
    """The kind of each built-in glossary word of a French text, in order ("la porte claque" → sound, sound). Words the
    glossary does not know count for nothing: no English reading here ("que", "dis" are no words in a script)."""
    glossary = _merge_glossaries(())
    word_kinds = load_glossary_kinds()
    pieces = _cut_pieces(french_text)
    kinds = []
    piece_index = 0
    while piece_index < len(pieces):
        key, piece_count = _find_glossary_key(pieces, piece_index, glossary)
        if key is not None:
            kinds.append(word_kinds[key])
        piece_index += piece_count
    return kinds


def is_known_word(piece: str, user_glossary: dict[str, str]) -> bool:
    """Whether a piece of a name or a direction gives an English word: in the glossary (through its forms and typos),
    or English itself, or a generic word."""
    glossary = _merge_glossaries(tuple(sorted(user_glossary.items())))
    key, _piece_count = _find_glossary_key([piece], 0, glossary)
    return key is not None or _is_english_word(piece) or piece in GENERIC_WORDS


def cut_pieces(name: str) -> list[str]:
    """A name or a text cut into lower-case pieces without accents (at anything not a letter, at camelCase)."""
    return _cut_pieces(name)


def _cut_pieces(name: str) -> list[str]:
    return [piece.lower() for piece in _PIECE_SEPARATOR.split(fold_accents(name)) if piece]


def _translate_pieces(pieces: list[str], glossary: "_Glossary", is_french: bool) -> list[str]:
    """The English words of one name (a file's or a folder's)."""
    english_words = []
    piece_index = 0
    while piece_index < len(pieces):
        key, piece_count = _find_glossary_key(pieces, piece_index, glossary)
        piece = pieces[piece_index]
        if key is not None and (is_french or not _is_english_word(piece)):
            if glossary[key]:  # an entry with no English: a word that says nothing alone
                english_words.append(glossary[key])
        else:
            piece_count = 1
            if _is_english_word(piece):
                english_words.append(piece)
        piece_index += piece_count
    return english_words


def _has_french_sign(pieces: list[str], glossary: "_Glossary") -> bool:
    """A glossary word that is not English, or several pieces matched together: the name is French."""
    for piece_index, piece in enumerate(pieces):
        key, piece_count = _find_glossary_key(pieces, piece_index, glossary)
        if key is not None and (piece_count > 1 or not _is_english_word(piece)):
            return True
    return False


def _find_glossary_key(pieces: list[str], piece_index: int, glossary: "_Glossary") -> tuple[str | None, int]:
    """The longest glossary key starting at this piece, and how many pieces it takes; a single piece is also looked
    up through its French forms."""
    for piece_count in range(min(glossary.longest_key_words, len(pieces) - piece_index), 1, -1):
        key = " ".join(pieces[piece_index : piece_index + piece_count])
        if key in glossary:
            return key, piece_count
    piece = pieces[piece_index]
    known_form = next((form for form in french_word_forms(piece) if form in glossary), None)
    if known_form is None and _may_be_misspelled(piece):
        known_form = next((edit for edit in _list_one_letter_edits(piece) if edit in glossary), None)
    return known_form, 1


def _may_be_misspelled(piece: str) -> bool:
    return len(piece) >= _SHORTEST_MISSPELLED_WORD and not _is_english_word(piece) and piece not in _load_french_words()


def _list_one_letter_edits(word: str) -> list[str]:
    """The words one letter away: a letter missing, doubled or wrong, two letters swapped (likeliest typos first)."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    splits = [(word[:index], word[index:]) for index in range(len(word) + 1)]
    inserted = [left + letter + right for left, right in splits for letter in letters]
    deleted = [left + right[1:] for left, right in splits if right]
    swapped = [left + right[1] + right[0] + right[2:] for left, right in splits if len(right) > 1]
    replaced = [left + letter + right[1:] for left, right in splits if right for letter in letters]
    return list(dict.fromkeys(inserted + deleted + swapped + replaced))


class _Glossary(dict):
    """The built-in glossary with the user's words, and how many words its longest key has."""

    longest_key_words = 1


@lru_cache(maxsize=4)
def _merge_glossaries(user_entries: tuple[tuple[str, str], ...]) -> _Glossary:
    """The built-in glossary with the user's words over it (once per user glossary: every sound of a library asks)."""
    glossary = _Glossary({**load_built_in_glossary(), **dict(user_entries)})
    glossary.longest_key_words = max((key.count(" ") + 1 for key in glossary), default=1)
    return glossary


def _is_english_word(piece: str) -> bool:
    return len(piece) >= _SHORTEST_ENGLISH_WORD and piece not in GENERIC_WORDS and piece in _load_english_words()


@lru_cache(maxsize=1)
def _load_french_words() -> set[str]:
    """The French word list without accents, as the pieces are (loaded once)."""
    return {fold_accents(word) for word in SpellChecker(language="fr", distance=1).word_frequency.keys()}


@lru_cache(maxsize=1)
def _load_english_words() -> SpellChecker:
    """The English word list, loaded once (a few hundredths of a second)."""
    return SpellChecker(language="en", distance=1)
