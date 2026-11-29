"""The French and English dictionaries of `pyspellchecker`, loaded once for the whole app.

The script's spelling (dialog_spelling.py) and the words of sound file names (file_name_words.py) share them: each
takes a few hundredths of a second to load and some megabytes of memory.
"""

from functools import lru_cache

from spellchecker import SpellChecker

FRENCH, ENGLISH = "fr", "en"


@lru_cache(maxsize=2)
def load_dictionary(language: str) -> SpellChecker:
    """`language`: FRENCH or ENGLISH. Distance 1: the suggestions stay instant."""
    return SpellChecker(language=language, distance=1)
