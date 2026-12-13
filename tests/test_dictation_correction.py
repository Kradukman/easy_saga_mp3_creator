"""A dictated sentence corrected into the script's names and words, never rewritten (the local AI model's proposals
included: measured, it translates, swaps names and rewords; those are dropped)."""

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.script.editing.dictation_correction import (
    DictationVocabulary,
    WordCorrection,
    build_check_system_message,
    fix_doubtful_words,
    keep_safe_changes,
)

_VOCABULARY = DictationVocabulary("fr", ("Joe", "Marguerite", "Kévin", "Mère Michel"), ("grincement", "sabord"))


def _fix(sentence: str, vocabulary: DictationVocabulary = _VOCABULARY) -> str:
    return fix_doubtful_words(sentence, vocabulary, get_configuration().dictation.correction)[0]


def test_a_name_heard_with_other_accents_or_case_is_spelled_as_in_the_script():
    corrected, corrections = fix_doubtful_words(
        "Je pars avec kevin et mère michel.", _VOCABULARY, get_configuration().dictation.correction
    )
    assert corrected == "Je pars avec Kévin et Mère Michel."
    assert corrections == [WordCorrection("kevin", "Kévin"), WordCorrection("mère michel", "Mère Michel")]


def test_a_doubtful_word_becomes_the_alike_name_even_with_a_capital():
    assert _fix("Je vais au marché avec Margerite.") == "Je vais au marché avec Marguerite."


def test_a_name_heard_as_two_words_is_joined():
    assert _fix("Margue rite dit bonjour.") == "Marguerite dit bonjour."


def test_a_right_word_after_a_doubtful_one_is_never_swallowed():
    assert _fix("Le sabor du navire.") == "Le sabord du navire."


def test_glossary_words_are_written_with_the_dictionary_accents():
    vocabulary = DictationVocabulary("fr", known_words=("fenetre",))  # the glossary stores words without accents
    assert _fix("Une fenettre claque.", vocabulary) == "Une fenêtre claque."


def test_dictionary_words_and_unlike_words_are_left_alone():
    assert _fix("Joe says hello guys.") == "Joe says hello guys."
    assert _fix("Un zorglub passe.") == "Un zorglub passe."  # like no known word


def test_an_english_word_in_a_french_dialog_and_short_words_are_left_alone():
    vocabulary = DictationVocabulary("fr", known_words=("bete", "cool"))
    assert _fix("I bet you are!", vocabulary) == "I bet you are!"  # "bet" is English, and short
    assert _fix("Trop cool, mec.", vocabulary) == "Trop cool, mec."
    assert _fix("Un tru.", DictationVocabulary("fr", known_words=("trou",))) == "Un tru."  # 0.86 alike, but 3 letters


def test_the_ai_model_may_only_turn_a_doubtful_word_into_an_alike_known_one():
    corrected, corrections = keep_safe_changes(
        "Un grincemant de porte et Margue rite.",
        "Un grincement de porte et Marguerite.",
        _VOCABULARY,
        get_configuration().dictation.correction,
    )
    assert corrected == "Un grincement de porte et Marguerite."
    assert corrections == [WordCorrection("grincemant", "grincement"), WordCorrection("Margue rite", "Marguerite")]


def test_what_the_ai_model_did_wrong_in_the_measures_is_dropped():
    def keep(sentence: str, proposed: str) -> str:
        return keep_safe_changes(sentence, proposed, _VOCABULARY, get_configuration().dictation.correction)[0]

    assert keep("Joe says hello guys", "Marguerite says hello guys") == "Joe says hello guys"  # a right name swapped
    assert keep("Je vais au marché.", "Je vais au marché demain.") == "Je vais au marché."  # words added
    assert keep("Joe dit je vais au marché.", "Joe dit qu'elle va au marché.") == "Joe dit je vais au marché."
    assert keep("Je vais au marché.", "I am going to the market.") == "Je vais au marché."  # a translation


def test_the_ai_model_is_told_the_language_and_the_characters():
    rules = get_configuration().dictation.correction
    system_message = build_check_system_message(_VOCABULARY, rules)
    assert "French" in system_message and "Joe, Marguerite" in system_message
    assert "English" in build_check_system_message(DictationVocabulary("en"), rules)
