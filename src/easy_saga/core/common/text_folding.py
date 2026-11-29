"""Text compared without its accents, ligatures or case: the one place that folds text in the core.

Names ("Élise" = "elise"), dialogs and clips ("cœur" = "coeur"), file names and glossary words, recording markers
all fold the same way here; each caller then splits words with its own rule when the difference is intended (file
names cut at camelCase, spelling keeps apostrophes, dialogs keep digits).
"""

import re
import unicodedata

# Letters that do not decompose into a letter and an accent: spelled out ("cœur" → "coeur").
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "Oe", "æ": "ae", "Æ": "Ae", "ß": "ss"})


def fold_accents(text: str) -> str:
    """The text without accents and ligatures, case kept: "Élève" → "Eleve", "cœur" → "coeur"."""
    decomposed_text = unicodedata.normalize("NFKD", text.translate(_LIGATURES))
    return "".join(character for character in decomposed_text if not unicodedata.combining(character))


def fold_text(text: str) -> str:
    """The text without accents, ligatures or case: "Œil" → "oeil"."""
    return fold_accents(text).casefold()


def split_words(text: str, word_pattern: str = r"[a-z0-9]+") -> list[str]:
    """The folded text's words by `word_pattern` (default: letters and digits):
    "Aïe, l'épée !" → ["aie", "l", "epee"]."""
    return re.findall(word_pattern, fold_text(text))
