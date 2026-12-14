"""Correct a dictated sentence: misheard words into the script's names and words, without ever rewriting it.

Two steps, after the speech model:
1. `fix_doubtful_words` (instant, always): a character's name written with other accents or case gets the script's
   spelling ("Kevin" → "Kévin"); a word neither the French nor the English dictionary knows ("Margerite", or two
   words: "Margue rite") is replaced by the most alike character name, glossary word or word of the script, when
   alike enough and long enough (`dictation.toml` [correction]). Both dictionaries: an English word said in French
   dialogue ("cool", "bet") is not a mistake.
2. `keep_safe_changes` (after the local AI model proposed a corrected sentence): of its changes, only those turning
   one or two words, one of them doubtful, into known words spelled alike are kept. Measured: the model also
   translates a French sentence, swaps a right name for another, rewrites "je vais" as "qu'elle va": those are
   dropped.
"""

import difflib
import re
from dataclasses import dataclass, field
from functools import lru_cache

from easy_saga.core.common.configuration.sections import DictationCorrectionRules
from easy_saga.core.common.languages import ENGLISH, FRENCH
from easy_saga.core.common.spelling_dictionaries import load_dictionary
from easy_saga.core.common.text_folding import fold_text
from easy_saga.core.episode.script.dialog_spelling import DialogSpellChecker
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern, name_key

_WORD_PATTERN = r"[^\W\d_]+(?:['’-][^\W\d_]+)*"  # a word with its letters as written (accents kept)
_LANGUAGE_NAMES = {ENGLISH: "English"}
_DEFAULT_LANGUAGE_NAME = "French"


@dataclass(frozen=True)
class WordCorrection:
    """A word (or two) of the sentence replaced: what was heard, what is written."""

    heard_text: str
    written_text: str


@dataclass(frozen=True)
class DictationVocabulary:
    """What a dictated word may be corrected into.

    Attributes:
        language: The dictionary's language ("fr", "en").
        character_names: The script's characters, as spelled there.
        known_words: Words that are right though not in the dictionary: the glossary's, the script's.
    """

    language: str
    character_names: tuple[str, ...] = ()
    known_words: tuple[str, ...] = ()
    _spell_checkers: tuple[DialogSpellChecker, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        spell_checkers = (DialogSpellChecker(FRENCH), DialogSpellChecker(ENGLISH))
        for spell_checker in spell_checkers:
            spell_checker.set_accepted_words(self.character_names + self.known_words)
        object.__setattr__(self, "_spell_checkers", spell_checkers)

    def is_doubtful(self, word: str) -> bool:
        """True when the word is in neither dictionary, nor a name or a known word (even with a capital)."""
        return not any(
            spell_checker.is_accepted_word(word, is_capital_a_name=False) for spell_checker in self._spell_checkers
        )

    def is_known(self, word: str) -> bool:
        """True when the word is in the dictionary, a name or a known word."""
        return not self.is_doubtful(word)


def fix_doubtful_words(
    sentence: str, vocabulary: DictationVocabulary, rules: DictationCorrectionRules
) -> tuple[str, list[WordCorrection]]:
    """The sentence with the names spelled as in the script and its doubtful words replaced by alike known words."""
    corrections: list[WordCorrection] = []
    sentence = _respell_names(sentence, vocabulary.character_names, corrections)
    candidates = _build_candidates(vocabulary)
    words = _find_words(sentence)
    replacements: list[tuple[int, int, str]] = []
    word_index = 0
    while word_index < len(words):
        replacement = _find_replacement(sentence, words, word_index, vocabulary, candidates, rules)
        if replacement is None:
            word_index += 1
            continue
        joined_count, written_text = replacement
        start, end = words[word_index][1], words[word_index + joined_count - 1][2]
        replacements.append((start, end, written_text))
        corrections.append(WordCorrection(sentence[start:end], written_text))
        word_index += joined_count
    return _apply_replacements(sentence, replacements), corrections


def keep_safe_changes(
    sentence: str, proposed_sentence: str, vocabulary: DictationVocabulary, rules: DictationCorrectionRules
) -> tuple[str, list[WordCorrection]]:
    """The sentence with only the proposed changes that turn one or two words, one of them doubtful, into known words
    alike enough ("Margue rite" → "Marguerite", "grincemant" → "grincement").

    The rest of the proposal (other words, punctuation, a translation, a rewording) is ignored.
    """
    heard_words, proposed_words = _find_words(sentence), _find_words(proposed_sentence)
    word_matcher = difflib.SequenceMatcher(
        None,
        [fold_text(word) for word, _start, _end in heard_words],
        [fold_text(word) for word, _s, _e in proposed_words],
    )
    replacements: list[tuple[int, int, str]] = []
    corrections: list[WordCorrection] = []
    for operation, heard_start, heard_end, proposed_start, proposed_end in word_matcher.get_opcodes():
        heard_part, proposed_part = heard_words[heard_start:heard_end], proposed_words[proposed_start:proposed_end]
        if operation != "replace" or not _is_safe_change(heard_part, proposed_part, vocabulary, rules):
            continue
        start, end = heard_part[0][1], heard_part[-1][2]
        written_text = proposed_sentence[proposed_part[0][1] : proposed_part[-1][2]]
        replacements.append((start, end, written_text))
        corrections.append(WordCorrection(sentence[start:end], written_text))
    return _apply_replacements(sentence, replacements), corrections


def prepare_vocabulary(vocabulary: DictationVocabulary) -> None:
    """Read the dictionary's spellings now (0.2 s the first time), in the background, not at the first sentence."""
    _list_dictionary_spellings(vocabulary.language)


def build_check_system_message(vocabulary: DictationVocabulary, rules: DictationCorrectionRules) -> str:
    """What the local AI model is asked: fix misheard words only, keep the language and the wording."""
    language_name = _LANGUAGE_NAMES.get(vocabulary.language, _DEFAULT_LANGUAGE_NAME)
    character_names = ", ".join(vocabulary.character_names[: rules.largest_names_told]) or "none yet"
    return (
        f"You correct speech recognition errors in one dictated line of a {language_name} radio drama script. "
        f"Characters: {character_names}. Keep the language and the wording. Only replace words that were misheard. "
        "Answer with the corrected line only."
    )


def _respell_names(sentence: str, character_names: tuple[str, ...], corrections: list[WordCorrection]) -> str:
    """ "kevin" → "Kévin": the same name as the script's, spelled as there."""
    names_by_key = {name_key(name): name for name in character_names if name.strip()}

    def respell(name_match: re.Match) -> str:
        script_name = names_by_key.get(name_key(name_match.group()), name_match.group())
        if script_name != name_match.group():
            corrections.append(WordCorrection(name_match.group(), script_name))
        return script_name

    return build_whole_word_pattern(names_by_key.values()).sub(respell, sentence)


def _find_replacement(
    sentence: str,
    words: list[tuple[str, int, int]],
    word_index: int,
    vocabulary: DictationVocabulary,
    candidates: dict[str, str],
    rules: DictationCorrectionRules,
) -> tuple[int, str] | None:
    """(how many words, the known word) to write for the doubtful word at `word_index`, or None.

    The word alone first; joined with the next one only when alone it is like no known word ("Margue rite"), so a
    right word after it is never swallowed ("sabor du" is "sabord du", not "sabord").
    """
    heard_word = words[word_index][0]
    if len(heard_word) < rules.shortest_corrected_letters or not vocabulary.is_doubtful(heard_word):
        return None
    for joined_count in range(1, rules.largest_joined_words + 1):
        if word_index + joined_count > len(words):
            break
        heard_text = sentence[words[word_index][1] : words[word_index + joined_count - 1][2]]
        close_keys = difflib.get_close_matches(
            _join_key(heard_text), candidates.keys(), n=1, cutoff=rules.similar_word_smallest_similarity
        )
        if close_keys:
            return joined_count, _match_first_letter(candidates[close_keys[0]], words[word_index][0])
    return None


def _build_candidates(vocabulary: DictationVocabulary) -> dict[str, str]:
    """Each known word or name by its key (folded, without spaces), spelled as it is written."""
    spellings_by_fold = _list_dictionary_spellings(vocabulary.language)
    candidates = {}
    for known_word in vocabulary.known_words:
        word_key = _join_key(known_word)
        # A glossary word is stored without accents: written as the dictionary writes it, when it knows it.
        candidates.setdefault(word_key, spellings_by_fold.get(name_key(known_word), known_word))
    for character_name in vocabulary.character_names:  # a name wins over a word with the same letters
        candidates[_join_key(character_name)] = character_name
    return candidates


@lru_cache(maxsize=2)
def _list_dictionary_spellings(language: str) -> dict[str, str]:
    """The dictionary's words by their folded form ("fenetre" → "fenêtre"), the most frequent spelling."""
    word_frequency = load_dictionary(language).word_frequency
    spellings_by_fold: dict[str, str] = {}
    for word in sorted(word_frequency.keys(), key=word_frequency.__getitem__):  # the most frequent last: it wins
        spellings_by_fold[fold_text(word)] = word
    return spellings_by_fold


def _is_safe_change(
    heard_part: list[tuple[str, int, int]],
    proposed_part: list[tuple[str, int, int]],
    vocabulary: DictationVocabulary,
    rules: DictationCorrectionRules,
) -> bool:
    """One or two words, one of them doubtful and long enough, become one or two known words spelled alike."""
    if len(heard_part) > rules.largest_joined_words or len(proposed_part) > rules.largest_joined_words:
        return False
    if not any(
        len(word) >= rules.shortest_corrected_letters and vocabulary.is_doubtful(word) for word, _s, _e in heard_part
    ):
        return False
    if not all(vocabulary.is_known(word) for word, _start, _end in proposed_part):
        return False
    heard_key = "".join(_join_key(word) for word, _start, _end in heard_part)
    proposed_key = "".join(_join_key(word) for word, _start, _end in proposed_part)
    return difflib.SequenceMatcher(None, heard_key, proposed_key).ratio() >= rules.similar_word_smallest_similarity


def _join_key(text: str) -> str:
    """ "Margue rite" and "Marguerite" alike: folded, without spaces."""
    return "".join(name_key(text).split())


def _find_words(text: str) -> list[tuple[str, int, int]]:
    """The words of the text as written (accents and case kept), with where each is."""
    return [
        (word_match.group(), word_match.start(), word_match.end()) for word_match in re.finditer(_WORD_PATTERN, text)
    ]


def _apply_replacements(sentence: str, replacements: list[tuple[int, int, str]]) -> str:
    for start, end, written_text in sorted(replacements, reverse=True):
        sentence = sentence[:start] + written_text + sentence[end:]
    return sentence


def _match_first_letter(written_text: str, heard_word: str) -> str:
    """A word heard with a capital (a sentence's start) keeps it; a name keeps its own."""
    if heard_word[:1].isupper() and written_text[:1].islower():
        return written_text[:1].upper() + written_text[1:]
    return written_text
