"""Tests for joining back the lines a file wrapped out of one paragraph."""

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.episode.script.analysis.paragraph_joining import has_wrapped_lines, join_wrapped_lines
from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.script_line import ScriptLine, TextRun

INLINE_COLON_PROFILE = ScriptFormatProfile(CharacterCueStyle.INLINE, ":")


def _wrapped(text: str) -> ScriptLine:
    return ScriptLine(text=text, continues_previous_line=True)


def _texts(lines: tuple[ScriptLine, ...]) -> list[str]:
    return [script_line.text for script_line in lines]


def test_wrapped_line_is_joined_to_the_previous_one():
    lines = (
        ScriptLine(text="Obiwan : Je conçois difficilement qu’il ait mangé un repas"),
        _wrapped("de MA composition."),
        ScriptLine(text="Luc : Hein ?"),
    )

    joined_lines = join_wrapped_lines(lines, INLINE_COLON_PROFILE)

    assert _texts(joined_lines) == [
        "Obiwan : Je conçois difficilement qu’il ait mangé un repas de MA composition.",
        "Luc : Hein ?",
    ]
    assert has_wrapped_lines(lines) and not has_wrapped_lines(joined_lines)


def test_wrapped_looking_cue_of_a_speaking_character_stays_its_own_line():
    lines = (
        ScriptLine(text="Luc : Calme-toi."),
        ScriptLine(text="Chef 2 : Je sacrifierais volontiers une étoile contre une victoire future."),
        _wrapped("Luc : Sauf que vous n’êtes pas Vador."),
    )

    joined_lines = join_wrapped_lines(lines, INLINE_COLON_PROFILE)

    assert len(joined_lines) == 3
    assert joined_lines[2].continues_previous_line  # kept apart: still marked


def test_name_of_a_character_who_never_speaks_does_not_stop_the_join():
    lines = (ScriptLine(text="Luc : On dirait que le seigneur"), _wrapped("Vador attaque : courez !"))

    assert _texts(join_wrapped_lines(lines, INLINE_COLON_PROFILE)) == [
        "Luc : On dirait que le seigneur Vador attaque : courez !"
    ]


def test_bracketed_direction_and_heading_are_not_joined():
    lines = (
        ScriptLine(text="Kradukman : Tasheman épisode 8 : le choix, Yoda et la fuite."),
        _wrapped("[BOM]"),
        _wrapped("Séquence 2"),
    )

    assert len(join_wrapped_lines(lines, INLINE_COLON_PROFILE)) == 3


def test_end_of_a_wrapped_italic_direction_is_joined():
    lines = (
        ScriptLine(text="(Baka s'agrippe au monstre pour lui faire lâcher", is_italic=True),
        ScriptLine(text="un Chocobo)", is_italic=True, continues_previous_line=True),
    )

    joined_lines = join_wrapped_lines(lines, INLINE_COLON_PROFILE)

    assert _texts(joined_lines) == ["(Baka s'agrippe au monstre pour lui faire lâcher un Chocobo)"]
    assert joined_lines[0].is_italic


def test_dialog_under_a_name_only_cue_is_not_joined_to_the_name():
    profile = ScriptFormatProfile(CharacterCueStyle.NAME_LINE_WITH_COLON)
    lines = (ScriptLine(text="Tyfus :"), _wrapped("Piouf, ça fait du bien."))

    assert len(join_wrapped_lines(lines, profile)) == 2


def test_joined_line_keeps_the_runs_of_both_parts():
    first_line = ScriptLine(text="Il dit bonjour ", runs=(TextRun(3, 6, is_bold=True),))
    second_line = ScriptLine(text="  très fort.", runs=(TextRun(2, 6, is_italic=True),))

    joined_line = first_line.joined_with(second_line)

    assert joined_line.text == "Il dit bonjour très fort."
    assert [joined_line.text[run.start : run.end] for run in joined_line.runs] == ["dit", "très"]
    assert joined_line.runs[1].is_italic
