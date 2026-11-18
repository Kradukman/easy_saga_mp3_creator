"""When two character names are the same name, and where a name is written in a text.

The one place for comparing names: case, extra spaces and accents never make two names differ
("Élise  Martin" = "elise martin"). `name_key` gives the identity of a name; `build_whole_word_pattern`
finds names as whole words in a text with the same tolerance ("AL" is not in "ALINE").
"""

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache

_COMBINING_MARKS = "[̀-ͯ]*"  # accents written as separate marks after a letter
_ACCENTED_LETTERS_RANGE = range(0x00C0, 0x0250)  # Latin-1 supplement and Latin extended A / B


def remove_accents(text: str) -> str:
    """The text with its accents removed: "Élève" -> "Eleve"."""
    decomposed_text = unicodedata.normalize("NFKD", text)
    return "".join(character for character in decomposed_text if not unicodedata.combining(character))


def name_key(name: str) -> str:
    """The identity of a name, without case, extra spaces or accents: "Élève  1" -> "eleve 1"."""
    return " ".join(remove_accents(name).casefold().split())


def build_whole_word_pattern(names: Iterable[str]) -> re.Pattern:
    """A pattern finding any of the names as a whole word, ignoring case, accents and the number of spaces.

    The longest names are tried first, so "Joe Black" is found as a whole, not its "Joe". Empty names are ignored
    (with no name left, the pattern finds nothing).
    """
    name_keys = sorted({name_key(name) for name in names if name.strip()}, key=len, reverse=True)
    return _compile_names_pattern(tuple(name_keys))


@lru_cache(maxsize=512)
def _compile_names_pattern(name_keys: tuple[str, ...]) -> re.Pattern:
    if not name_keys:
        return re.compile(r"(?!)")
    names_regex = "|".join(r"\s+".join(_build_word_regex(word) for word in key.split()) for key in name_keys)
    return re.compile(r"(?<!\w)(?:" + names_regex + r")(?!\w)", re.IGNORECASE)


def _build_word_regex(word: str) -> str:
    """Each letter also matches its accented forms ("e" -> [eéèêë…])."""
    accented_letters_by_letter = _list_accented_letters()
    letter_regexes = []
    for letter in word:
        accented_letters = accented_letters_by_letter.get(letter, "")
        if accented_letters:
            letter_regexes.append("[" + re.escape(letter + accented_letters) + "]" + _COMBINING_MARKS)
        else:
            letter_regexes.append(re.escape(letter))
    return "".join(letter_regexes)


@lru_cache(maxsize=1)
def _list_accented_letters() -> dict[str, str]:
    """Base letter -> its accented lower-case forms ("e" -> "èéêë…"); the pattern ignores case."""
    accented_letters_by_letter: dict[str, str] = {}
    for code_point in _ACCENTED_LETTERS_RANGE:
        accented_letter = chr(code_point).lower()
        base_letter = remove_accents(accented_letter)
        if len(base_letter) == 1 and base_letter != accented_letter and base_letter.isalpha():
            if accented_letter not in accented_letters_by_letter.get(base_letter, ""):
                accented_letters_by_letter[base_letter] = (
                    accented_letters_by_letter.get(base_letter, "") + accented_letter
                )
    return accented_letters_by_letter


def add_missing_names(names: tuple[str, ...], other_names: Iterable[str]) -> tuple[str, ...]:
    """`names`, then the other names that are not one of them (by `name_key`), in order."""
    known_keys = {name_key(name) for name in names}
    missing_names = []
    for other_name in other_names:
        if name_key(other_name) not in known_keys:
            known_keys.add(name_key(other_name))
            missing_names.append(other_name)
    return names + tuple(missing_names)
