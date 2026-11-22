"""Tests for renaming a character in a script's text and in the user's character decisions."""

from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
    list_merged_variants,
    without_unused_merges,
)
from easy_saga.core.episode.script.character_rename import (
    contains_name,
    match_case_style,
    rename_in_character_decisions,
    rename_in_text,
    rename_names_in_text,
)


def test_a_name_is_renamed_as_a_whole_word_in_its_case_style():
    assert rename_in_text("TYFUS", "Tyfus", "Tyfius") == "TYFIUS"
    assert rename_in_text("Tyfus + THUNA", "tyfus", "Tyfius") == "Tyfius + THUNA"
    assert rename_in_text("ALINE + AL", "Al", "Bob") == "ALINE + BOB"
    assert rename_in_text("Thuna", "Tyfus", "Tyfius") == "Thuna"


def test_contains_name_and_case_style():
    assert contains_name("JOE + MIKE", "mike") and not contains_name("MIKEY", "Mike")
    assert match_case_style("Lala", "TYFUS") == "LALA"
    assert match_case_style("Lala", "Tyfus") == "Lala"


def test_decisions_follow_the_rename():
    decisions = (
        CharacterDecisions()
        .with_merge("TYFU", "Tyfus")
        .with_split("Tyfus + Thuna", ("Tyfus", "Thuna"))
        .with_line_speakers([(4, "Tous - Hourra", ("Tyfus", "Thuna"))])
        .with_dismissed_pair("Tyfus", "Typhus")
    )

    renamed = rename_in_character_decisions(decisions, "Tyfus", "Tyfius")

    assert renamed.merged_names == (("TYFU", "Tyfius"),)
    assert renamed.split_names == (("Tyfius + Thuna", ("Tyfius", "Thuna")),)
    assert renamed.line_speakers == ((4, "Tous - Hourra", ("Tyfius", "Thuna")),)
    assert renamed.dismissed_similar_pairs == (("Tyfius", "Typhus"),)


def test_the_names_merged_into_a_character_are_found_and_renamed_with_it():
    decisions = CharacterDecisions().with_merge("Joey", "Jo").with_merge("Jo", "Joe").with_merge("Mik", "Mike")

    assert set(list_merged_variants(decisions, "Joe")) == {"Joey", "Jo"}
    assert rename_names_in_text("JOEY + MIKE", ("Joe", "Joey", "Jo"), "Joseph") == "JOSEPH + MIKE"
    assert rename_names_in_text("Joe Black", ("Joe", "Joe Black"), "Joe") == "Joe"  # one pass, longest first


def test_a_merge_is_forgotten_once_no_cue_uses_its_name():
    # A chain: Joey -> Jo -> Joe (Jo itself is no longer written).
    decisions = CharacterDecisions().with_merge("Jo", "Joe").with_merge("Joey", "Jo").with_merge("Mik", "Mike")

    assert without_unused_merges(decisions, ("JOEY", "Joe", "Mike")).merged_names == (("Jo", "Joe"), ("Joey", "Jo"))
    assert without_unused_merges(decisions, ("Joe", "Mike")).merged_names == ()


def test_rename_and_contains_ignore_accents():
    assert contains_name("ÉLISE (off)", "Elise")
    assert rename_names_in_text("ÉLISE (off)", ("Elise",), "Margot") == "MARGOT (off)"
