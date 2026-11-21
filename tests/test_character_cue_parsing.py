"""Tests for character cue parsing in each writing convention."""

import pytest

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.analysis.character_cue_parsing import (
    CharacterCueStyle,
    parse_character_cue,
)
from easy_saga.core.episode.script.script_line import ScriptLine


def _parse_first_line(first_line: ScriptLine, cue_style: CharacterCueStyle, inline_separator: str = ""):
    """Parse a cue on a line followed by a dialog line."""
    lines = (first_line, ScriptLine(text="Bonjour."))
    return parse_character_cue(lines, 0, cue_style, inline_separator)


def _qualifier_texts(line_text: str, cue) -> list[str]:
    return [line_text[start:end] for start, end in cue.qualifier_spans]


def test_name_line_with_colon():
    cue = _parse_first_line(ScriptLine(text="Tyfus : "), CharacterCueStyle.NAME_LINE_WITH_COLON)
    assert cue.name == "Tyfus" and cue.dialog_start is None


def test_casting_line_is_not_a_name_line_with_colon():
    assert _parse_first_line(ScriptLine(text="Tyfus : Siridius"), CharacterCueStyle.NAME_LINE_WITH_COLON) is None


def test_centered_name_with_voice_over_suffix():
    line_text = "Mike Powel VO "
    cue = _parse_first_line(ScriptLine(text=line_text, is_centered=True), CharacterCueStyle.CENTERED_NAME_LINE)
    assert cue.name == "Mike Powel"
    assert _qualifier_texts(line_text, cue) == ["VO"]


def test_voice_over_prefix_and_parenthesized_qualifier():
    cue = _parse_first_line(ScriptLine(text="VO Tyfus :"), CharacterCueStyle.NAME_LINE_WITH_COLON)
    assert cue.name == "Tyfus"
    line_text = "Zarbi (voix off)"
    cue = _parse_first_line(ScriptLine(text=line_text, is_centered=True), CharacterCueStyle.CENTERED_NAME_LINE)
    assert cue.name == "Zarbi" and _qualifier_texts(line_text, cue) == ["(voix off)"]


def test_centered_sentence_is_not_a_cue():
    line = ScriptLine(text="Ecrit par Kradukman et Piwil.", is_centered=True)
    assert _parse_first_line(line, CharacterCueStyle.CENTERED_NAME_LINE) is None


def test_name_line_needs_dialog_below():
    lines = (ScriptLine(text="ERNEST"), ScriptLine(text=""), ScriptLine(text=""))
    assert parse_character_cue(lines, 0, CharacterCueStyle.UPPERCASE_NAME_LINE) is None


def test_uppercase_name_with_dialog_after_one_blank_line():
    lines = (ScriptLine(text="ERNEST"), ScriptLine(text=""), ScriptLine(text="Bonjour."))
    assert parse_character_cue(lines, 0, CharacterCueStyle.UPPERCASE_NAME_LINE).name == "ERNEST"


@pytest.mark.parametrize(
    ("line_text", "separator", "expected_name", "expected_qualifiers", "expected_dialog"),
    [
        ("Guillaume: Bon ben... On y est", ":", "Guillaume", [], "Bon ben... On y est"),
        ("Juge - (coup de marteau) Silence !", " - ", "Juge", [], "(coup de marteau) Silence !"),
        ("OUVRIER 1, megaphone -- Attention !", " -- ", "OUVRIER 1", [" megaphone"], "Attention !"),
        (
            "Feuille (Richoult sera caché) - (hurlant) 2 PLUS 2",
            " - ",
            "Feuille",
            ["(Richoult sera caché)"],
            "(hurlant) 2 PLUS 2",
        ),
    ],
)
def test_inline_cues(line_text, separator, expected_name, expected_qualifiers, expected_dialog):
    cue = _parse_first_line(ScriptLine(text=line_text), CharacterCueStyle.INLINE, separator)
    assert cue.name == expected_name
    assert _qualifier_texts(line_text, cue) == expected_qualifiers
    assert line_text[cue.dialog_start :].strip() == expected_dialog


def test_inline_sentence_with_colon_is_not_a_cue():
    line = ScriptLine(text="Mais je te dis que la porte était ouverte : regarde")
    assert _parse_first_line(line, CharacterCueStyle.INLINE, ":") is None


def test_normalized_names_ignore_case_and_spaces():
    assert name_key("Mike  powel") == name_key("Mike Powel")


def test_inline_dash_separators_are_equivalent():
    # Word's AutoCorrect turns some " - " into " – " in the same script.
    line_text = "Juge – Retrouvé dans la cuisine ?"
    cue = _parse_first_line(ScriptLine(text=line_text), CharacterCueStyle.INLINE, " - ")
    assert cue.name == "Juge"
    assert line_text[cue.dialog_start :].strip() == "Retrouvé dans la cuisine ?"


def test_inline_separator_inside_parentheses_belongs_to_the_qualifier():
    line_text = "Luc (EQ : porte) : Mike ? Ça va ?"
    cue = _parse_first_line(ScriptLine(text=line_text), CharacterCueStyle.INLINE, ":")
    assert cue.name == "Luc"
    assert _qualifier_texts(line_text, cue) == ["(EQ : porte)"]
    assert line_text[cue.dialog_start :].strip() == "Mike ? Ça va ?"
