"""What a sound's file name says, in English: "pas_neige_01.aif" in folder "neige" → footsteps, snow.

The words come from the file name first, then from the folders between the library folder and the file (closest
first). A name is cut at anything that is not a letter (`_ - .`, digits, spaces) and between a lower and an upper case
letter ("doorSlam"); accents are folded. Each piece is looked up:
- in the glossary (`sound_glossary.py`, plus the user's words), several pieces together first ("machine a cafe");
  but when neither the file name nor its folders show a French sign (a glossary word that is not English, or several
  glossary pieces together), an English word keeps its English meaning ("FORT3" is a fort, not "loud"; in
  "pas_neige" "neige" is French: "pas" means footsteps);
- else kept when it is an English word of at least 3 letters (pyspellchecker's English list);
- else dropped: a word in another language the glossary does not know, an abbreviation, a code ("xd3434").
Generic words (bruitages, sfx, take, final…) are dropped. A name with no word left means nothing: audio only.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from spellchecker import SpellChecker

from easy_saga.core.application.sound_library.sound_glossary import BUILT_IN_GLOSSARY, GENERIC_WORDS, fold_accents

_SHORTEST_ENGLISH_WORD = 3
_LONGEST_GLOSSARY_KEY = 3  # pieces of the name looked up together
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
    glossary = {**BUILT_IN_GLOSSARY, **user_glossary}
    folder_names = (
        sound_path.parent.relative_to(library_folder).parts if sound_path.is_relative_to(library_folder) else ()
    )
    name_pieces = [_cut_pieces(name) for name in (sound_path.stem, *reversed(folder_names))]
    is_french = any(_has_french_sign(pieces, glossary) for pieces in name_pieces)
    file_words = _translate_pieces(name_pieces[0], glossary, is_french)
    folder_words = [word for pieces in name_pieces[1:] for word in _translate_pieces(pieces, glossary, is_french)]
    return NameWords(tuple(dict.fromkeys([*file_words, *folder_words])), " ".join(dict.fromkeys(file_words)))


def _cut_pieces(name: str) -> list[str]:
    return [piece.lower() for piece in _PIECE_SEPARATOR.split(fold_accents(name)) if piece]


def _translate_pieces(pieces: list[str], glossary: dict[str, str], is_french: bool) -> list[str]:
    """The English words of one name (a file's or a folder's)."""
    english_words = []
    piece_index = 0
    while piece_index < len(pieces):
        key, piece_count = _find_glossary_key(pieces, piece_index, glossary)
        piece = pieces[piece_index]
        if key is not None and (is_french or not _is_english_word(piece)):
            english_words.append(glossary[key])
        else:
            piece_count = 1
            if _is_english_word(piece):
                english_words.append(piece)
        piece_index += piece_count
    return english_words


def _has_french_sign(pieces: list[str], glossary: dict[str, str]) -> bool:
    """A glossary word that is not English, or several pieces matched together: the name is French."""
    for piece_index, piece in enumerate(pieces):
        key, piece_count = _find_glossary_key(pieces, piece_index, glossary)
        if key is not None and (piece_count > 1 or not _is_english_word(piece)):
            return True
    return False


def _find_glossary_key(pieces: list[str], piece_index: int, glossary: dict[str, str]) -> tuple[str | None, int]:
    """The longest glossary key starting at this piece, and how many pieces it takes."""
    for piece_count in range(min(_LONGEST_GLOSSARY_KEY, len(pieces) - piece_index), 0, -1):
        key = " ".join(pieces[piece_index : piece_index + piece_count])
        if key in glossary:
            return key, piece_count
    return None, 1


def _is_english_word(piece: str) -> bool:
    return len(piece) >= _SHORTEST_ENGLISH_WORD and piece not in GENERIC_WORDS and piece in _load_english_words()


@lru_cache(maxsize=1)
def _load_english_words() -> SpellChecker:
    """The English word list, loaded once (a few hundredths of a second)."""
    return SpellChecker(language="en", distance=1)
