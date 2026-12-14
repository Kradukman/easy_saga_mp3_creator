"""Whether a word ends a sentence, one way for every feature.

A word ends one when it ends with ".", "?", "!" or "…", maybe followed by closing quotes or brackets ("arrive.»"),
unless it is a short title or abbreviation ("M.", "Dr.", "etc."): "M. Dupont arrive." is one sentence. Used to cut a
transcript into sentences (`ml/transcript_sentences.py`) and a long subtitle after a sentence
(`core/episode/finish/subtitle_timing.py`).
"""

import re

_SENTENCE_END_PATTERN = re.compile(r"[.?!…]+[\"'»”)\]]*$")
_ABBREVIATIONS = frozenset({"m.", "mme.", "mlle.", "dr.", "mr.", "mrs.", "ms.", "st.", "vs.", "etc."})


def is_sentence_end(word_text: str) -> bool:
    """True when the word (spaces around it ignored) ends a sentence and is not an abbreviation."""
    stripped_text = word_text.strip()
    if stripped_text.lower() in _ABBREVIATIONS:
        return False
    return bool(_SENTENCE_END_PATTERN.search(stripped_text))
