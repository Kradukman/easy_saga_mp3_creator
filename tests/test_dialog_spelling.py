"""Tests for the dialogs' spelling: typos found, the oral style (elisions, names) left alone, spacing fixes."""

from easy_saga.core.episode.script.dialog_spelling import (
    DOUBLE_SPACE,
    ENGLISH,
    FRENCH,
    MISSING_SPACE,
    SPELLING,
    DialogSpellChecker,
    detect_dialog_language,
)


def _list_flagged(spell_checker: DialogSpellChecker, text: str) -> list[tuple[str, str]]:
    return [(text[issue.start : issue.end], issue.kind) for issue in spell_checker.find_issues(text)]


def test_a_typo_is_found_and_corrections_are_suggested_in_its_case():
    spell_checker = DialogSpellChecker(FRENCH)

    assert _list_flagged(spell_checker, "La navete part.") == [("navete", SPELLING)]
    assert spell_checker.suggest_corrections("navete")[0] == "navette"
    assert spell_checker.suggest_corrections("NAVETE")[0] == "NAVETTE"


def test_elisions_and_oral_forms_are_never_flagged():
    spell_checker = DialogSpellChecker(FRENCH)

    for oral_text in ("J'suis pas d'accord, t'as vu ?", "P'tit con.", "Qu'est-ce que tu fais aujourd'hui ?"):
        assert _list_flagged(spell_checker, oral_text) == []


def test_names_and_the_users_words_are_accepted():
    spell_checker = DialogSpellChecker(FRENCH)
    assert _list_flagged(spell_checker, "Tyfus arrive.") == []  # capitalized unknown word: a name
    flagged_words = _list_flagged(spell_checker, "Salut neli, on glandouille.")
    assert flagged_words == [("neli", SPELLING), ("glandouille", SPELLING)]

    spell_checker.set_accepted_words(["Neli Kergan", "glandouille"])

    assert _list_flagged(spell_checker, "Salut neli, on glandouille.") == []


def test_spacing_issues_come_with_their_fix_and_the_french_space_before_marks():
    french_checker = DialogSpellChecker(FRENCH)
    text = "Vite!  Partez."

    issues = french_checker.find_issues(text)

    assert [(issue.kind, text[issue.start : issue.end], issue.replacement) for issue in issues] == [
        (MISSING_SPACE, "!", " !"),
        (DOUBLE_SPACE, "  ", " "),
    ]
    assert [issue.kind for issue in DialogSpellChecker(ENGLISH).find_issues("Go!  Now.")] == [DOUBLE_SPACE]


def test_the_language_of_the_dialogs_is_detected():
    assert detect_dialog_language(["Hello there, how are you doing today?"]) == ENGLISH
    assert detect_dialog_language(["Salut, ça va bien ? On y va."]) == FRENCH
    assert detect_dialog_language([]) == FRENCH
