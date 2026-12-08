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


def split_words_with_spans(text: str, word_pattern: str = r"[a-z0-9]+") -> list[tuple[str, int, int]]:
    """The words of `split_words`, each with the span (start, end) of its piece of `text` between spaces: a slice of
    the original text, case and punctuation kept, finds them ("l'épée" gives "l" and "epee", both "l'épée")."""
    words = []
    for piece in re.finditer(r"\S+", text):
        for word in split_words(piece.group(), word_pattern):
            words.append((word, piece.start(), piece.end()))
    return words


def slice_words(text: str, first_word: int, last_word: int) -> str:
    """The original text from the word `first_word` to the word `last_word` (`split_words` indexes), as written:
    ("Hello Frank. I'm so happy.", 0, 1) → "Hello Frank."."""
    words = split_words_with_spans(text)
    if not words:
        return ""
    first_word = max(0, min(first_word, len(words) - 1))
    last_word = max(first_word, min(last_word, len(words) - 1))
    return text[words[first_word][1] : words[last_word][2]]
