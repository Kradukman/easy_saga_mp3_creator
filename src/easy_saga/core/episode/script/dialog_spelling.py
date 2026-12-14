"""Spelling and spacing of the dialogs: what is probably a typo, and how to fix it. Offline, from a dictionary.

Audio fiction dialogs are written as they are spoken, so the check is careful not to "correct" the oral style:
- elisions are never flagged: a word joined by an apostrophe to a short part ("j'suis", "t'as", "p'tit",
  "qu'est-ce", "aujourd'hui") is accepted as it is;
- names are not words of the dictionary: a capitalized unknown word ("Tyfus") is taken for a name, and the
  characters of the project are accepted whatever their case;
- the user's own words (the project dictionary) and the ignored words are accepted.
Spacing is checked too: double spaces, and in French the space before "? ! ; :".
Nothing is changed here: the issues are only found; the user decides (`suggest_corrections`, the fix of a spacing
issue). The dictionaries come with `pyspellchecker` (French and English word frequencies), loaded once.
"""

import re
from dataclasses import dataclass

from easy_saga.core.common.languages import ENGLISH, FRENCH
from easy_saga.core.common.spelling_dictionaries import load_dictionary
from easy_saga.core.episode.script.name_matching import name_key

SPELLING, DOUBLE_SPACE, MISSING_SPACE = "spelling", "double_space", "missing_space"

# A word: letters, with apostrophes inside or at its ends ("j'suis", "'fin"); digits and underscores are not letters.
_WORD_PATTERN = re.compile(r"['’]?[^\W\d_]+(?:['’-][^\W\d_]+)*['’]?")
_APOSTROPHES = ("'", "’")
_ELIDED_PART_MAX_LETTERS = 3  # j, t, qu, p, jusqu… : the short part of an elision
_DOUBLE_SPACE_PATTERN = re.compile(r"(?<=\S) {2,}(?=\S)")
_FRENCH_MISSING_SPACE_PATTERN = re.compile(r"(?<=[^\W\d_])([?!;:])")
_MAX_SUGGESTIONS = 5
_LANGUAGE_SAMPLE_WORDS = 400


@dataclass(frozen=True)
class SpellingIssue:
    """A possible mistake in a dialog line: `start`–`end` in the line's text.

    `replacement` is the fix of a spacing issue ("" for a spelling issue: the user picks a suggestion).
    """

    start: int
    end: int
    kind: str  # SPELLING, DOUBLE_SPACE or MISSING_SPACE
    replacement: str = ""


class DialogSpellChecker:
    """Finds the issues of dialog lines in one language, accepting the names and the user's words."""

    def __init__(self, language: str = FRENCH) -> None:
        self.language = language
        self._accepted_keys: set[str] = set()

    def set_accepted_words(self, accepted_words: set[str] | tuple[str, ...] | list[str]) -> None:
        """Words never flagged: the characters' names, the project dictionary, the ignored words."""
        self._accepted_keys = {name_key(word) for word in accepted_words}
        for word in accepted_words:  # "Jean-Luc", "Neli Kergan": each part of a name too
            self._accepted_keys.update(name_key(part) for part in re.split(r"[\s-]+", word) if part)

    def find_issues(self, text: str) -> list[SpellingIssue]:
        """The spelling and spacing issues of one dialog text, in reading order."""
        issues = [
            SpellingIssue(word_match.start(), word_match.end(), SPELLING)
            for word_match in _WORD_PATTERN.finditer(text)
            if not self.is_accepted_word(word_match.group())
        ]
        issues += _find_spacing_issues(text, self.language)
        return sorted(issues, key=lambda issue: issue.start)

    def is_accepted_word(self, word: str, is_capital_a_name: bool = True) -> bool:
        """True when the word is fine: known, a name, an elision, the user's, or too short to judge.

        `is_capital_a_name`: an unknown capitalized word is taken for a name ("Tyfus"); False for a word heard by the
        speech model, which writes a capital to any name it thinks it heard ("Margerite").
        """
        bare_word = word.strip("'’")
        if len(bare_word) <= 1 or name_key(bare_word) in self._accepted_keys:
            return True
        if any(apostrophe in bare_word for apostrophe in _APOSTROPHES):
            return _is_elision(bare_word) or all(
                self.is_accepted_word(part, is_capital_a_name) for part in re.split("['’]", bare_word)
            )
        if "-" in bare_word:  # "peut-être" is known; "dis-moi" is two words
            return self._is_known(bare_word) or all(
                self.is_accepted_word(part, is_capital_a_name) for part in bare_word.split("-")
            )
        if self._is_known(bare_word):
            return True
        return is_capital_a_name and bare_word[0].isupper()  # an unknown capitalized word: a name ("Tyfus", "Gaïa")

    def suggest_corrections(self, word: str) -> list[str]:
        """The likely right spellings of a word, the most frequent first, in the word's case style."""
        candidates = load_dictionary(self.language).candidates(word.lower()) or set()
        ranked_candidates = sorted(
            (candidate for candidate in candidates if candidate != word.lower()),
            key=lambda candidate: -load_dictionary(self.language).word_usage_frequency(candidate),
        )
        return [_match_case(candidate, word) for candidate in ranked_candidates[:_MAX_SUGGESTIONS]]

    def _is_known(self, word: str) -> bool:
        return bool(load_dictionary(self.language).known([word.lower()]))


def detect_dialog_language(dialog_texts: list[str]) -> str:
    """French or English: the language whose dictionary knows more of the words (French when it is a tie)."""
    words = [match.group().lower() for text in dialog_texts for match in _WORD_PATTERN.finditer(text)]
    sample_words = words[:_LANGUAGE_SAMPLE_WORDS]
    french_count = len(load_dictionary(FRENCH).known(sample_words))
    english_count = len(load_dictionary(ENGLISH).known(sample_words))
    return ENGLISH if english_count > french_count else FRENCH


def _is_elision(word: str) -> bool:
    """ "j'suis", "p'tit", "qu'il", "aujourd'hui": a part of 3 letters at most joined by an apostrophe."""
    parts = [part for part in re.split("['’]", word) if part]
    return len(parts) > 1 and any(len(part) <= _ELIDED_PART_MAX_LETTERS for part in parts)


def _find_spacing_issues(text: str, language: str) -> list[SpellingIssue]:
    issues = [
        SpellingIssue(space_match.start(), space_match.end(), DOUBLE_SPACE, " ")
        for space_match in _DOUBLE_SPACE_PATTERN.finditer(text)
    ]
    if language == FRENCH:  # French typography: a space before ? ! ; :
        issues += [
            SpellingIssue(mark_match.start(), mark_match.end(), MISSING_SPACE, " " + mark_match.group())
            for mark_match in _FRENCH_MISSING_SPACE_PATTERN.finditer(text)
        ]
    return issues


def _match_case(candidate: str, original_word: str) -> str:
    """ "Bonjuor" → "Bonjour", "BONJUOR" → "BONJOUR"."""
    if original_word.isupper():
        return candidate.upper()
    if original_word[:1].isupper():
        return candidate[:1].upper() + candidate[1:]
    return candidate
