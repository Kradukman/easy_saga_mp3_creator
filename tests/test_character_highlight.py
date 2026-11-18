"""Tests for the character highlight: colors of the selected characters and ranges on the cue lines."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.character_highlight import (
    DEFAULT_SLOT_COLORS,
    HighlightRange,
    assign_highlight_colors,
    find_next_cue_line,
    list_cue_highlight_ranges,
    move_ranges_to_elements,
)

SLOTS = ["#slot1", "#slot2", "#slot3"]

SCRIPT_TEXT = """SEQUENCE 01
(Panique dans la taverne)
Tyfus - (baille) Bien dormi.
Thuna - Ah ça oui, très bien.
Tyfus - On y va ?

SEQUENCE 02
[Bruitage de porte]
Thuna - Allez !
Tyfus + Thuna - Ensemble !
Tyfus - J'arrive.
"""
SHARED_CUE_LINE_INDEX = 9


def _analyze(tmp_path: Path, speakers_by_line_index: dict[int, tuple[str, ...]] | None = None):
    """The analyzed script, with the speakers of some lines replaced (as the user's decisions do)."""
    script_path = tmp_path / "script.txt"
    script_path.write_text(SCRIPT_TEXT, encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    speakers_by_line_index = speakers_by_line_index or {}
    classified_lines = tuple(
        replace(classified_line, speaker_names=speakers_by_line_index[classified_line.line_index])
        if classified_line.line_index in speakers_by_line_index
        else classified_line
        for classified_line in analyzed_script.classified_lines
    )
    return replace(analyzed_script, classified_lines=classified_lines)


def test_there_are_ten_default_slot_colors():
    assert len(DEFAULT_SLOT_COLORS) == 10 and len(set(DEFAULT_SLOT_COLORS)) == 10


def test_characters_take_the_slots_in_selection_order():
    assert assign_highlight_colors(["Mike", "Joe"], {}, SLOTS) == {"Mike": "#slot1", "Joe": "#slot2"}


def test_an_own_color_is_kept_and_its_slot_is_not_given_twice():
    own_colors = {"Joe": "#slot1", "Lala": "#ff0000"}

    colors = assign_highlight_colors(["Lala", "Mike", "Joe"], own_colors, SLOTS)

    assert colors == {"Lala": "#ff0000", "Joe": "#slot1", "Mike": "#slot2"}


def test_a_character_still_selected_keeps_its_color():
    previous_colors = {"Mike": "#slot1", "Joe": "#slot2"}

    assert assign_highlight_colors(["Joe"], {}, SLOTS, previous_colors) == {"Joe": "#slot2"}
    assert assign_highlight_colors(["Joe", "Lala"], {}, SLOTS, {"Joe": "#slot2"}) == {"Joe": "#slot2", "Lala": "#slot1"}
    # A color no longer among the slots (the settings changed) is given again.
    assert assign_highlight_colors(["Joe"], {}, SLOTS, {"Joe": "#gone"}) == {"Joe": "#slot1"}


def test_a_slot_color_owned_by_an_unselected_character_is_not_given():
    own_colors = {"Mike": "#slot1"}

    assert assign_highlight_colors(["Joe", "Lala"], own_colors, SLOTS) == {"Joe": "#slot2", "Lala": "#slot3"}
    # Joe had slot 1 before Mike took it as his own color: Joe gets the next free one.
    assert assign_highlight_colors(["Joe"], own_colors, SLOTS, {"Joe": "#slot1"}) == {"Joe": "#slot2"}


def test_slots_are_reused_when_all_are_taken():
    colors = assign_highlight_colors(["A", "B", "C", "D", "E"], {}, SLOTS)

    assert list(colors.values()) == ["#slot1", "#slot2", "#slot3", "#slot1", "#slot2"]


def test_only_the_selected_names_of_the_cues_are_colored(tmp_path: Path):
    analyzed_script = _analyze(tmp_path)

    highlight_ranges = list_cue_highlight_ranges(analyzed_script, {"Thuna": "#yellow"})

    assert highlight_ranges == [HighlightRange(3, 0, 5, "#yellow"), HighlightRange(8, 0, 5, "#yellow")]
    assert list_cue_highlight_ranges(analyzed_script, {}) == []


def test_a_shared_cue_shows_each_selected_name_in_its_color(tmp_path: Path):
    analyzed_script = _analyze(tmp_path, {SHARED_CUE_LINE_INDEX: ("Tyfus", "Thuna")})

    highlight_ranges = list_cue_highlight_ranges(analyzed_script, {"Tyfus": "#yellow", "Thuna": "#green"})

    assert [
        highlight_range for highlight_range in highlight_ranges if highlight_range.line_index == SHARED_CUE_LINE_INDEX
    ] == [HighlightRange(9, 0, 5, "#yellow"), HighlightRange(9, 8, 13, "#green")]


def test_a_name_not_written_in_the_cue_gets_an_equal_part_of_it(tmp_path: Path):
    analyzed_script = _analyze(tmp_path, {SHARED_CUE_LINE_INDEX: ("Tyfus", "Lala")})

    highlight_ranges = list_cue_highlight_ranges(analyzed_script, {"Tyfus": "#yellow", "Lala": "#blue"})

    assert [
        highlight_range for highlight_range in highlight_ranges if highlight_range.line_index == SHARED_CUE_LINE_INDEX
    ] == [HighlightRange(9, 0, 6, "#yellow"), HighlightRange(9, 6, 13, "#blue")]


def test_ranges_move_to_the_editor_element_they_start_in():
    # Line 0 is a scene (element 0); line 2 holds a cue at 0 (element 1) and a dialog at 8 (element 2).
    element_positions = [(0, 0), (2, 0), (2, 8)]
    highlight_ranges = [
        HighlightRange(2, 0, 5, "#yellow"),
        HighlightRange(2, 9, 12, "#green"),
        HighlightRange(7, 0, 3, "#blue"),
    ]

    assert move_ranges_to_elements(highlight_ranges, element_positions) == [
        HighlightRange(1, 0, 5, "#yellow"),
        HighlightRange(2, 1, 4, "#green"),
    ]


def test_the_next_cue_of_a_character_wraps_to_its_first_one(tmp_path: Path):
    analyzed_script = _analyze(tmp_path)

    assert find_next_cue_line(analyzed_script, "Tyfus", -1) == 2
    assert find_next_cue_line(analyzed_script, "Tyfus", 2) == 4
    assert find_next_cue_line(analyzed_script, "Tyfus", 10) == 2  # after the last one: back to the first
    assert find_next_cue_line(analyzed_script, "Lala", 0) is None
