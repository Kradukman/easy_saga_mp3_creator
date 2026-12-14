"""Tests for user corrections of segment types."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.analysis.type_corrections import (
    TypeCorrection,
    apply_type_corrections,
    remove_corrections_overlapping,
    snap_range_to_text,
    type_corrections_from_json,
    type_corrections_to_json,
)

EXPLOSIONS_LINE = "(Explosions en fond, fuites partout)"
SAMPLE_SCRIPT_TEXT = "\n".join(
    [
        "NELI -- Par ici! Il y a une navette prete a partir!",
        "",
        EXPLOSIONS_LINE,
        "",
        "KERGAN -- Putain mais tout est bouche!",
        "NELI -- Ok! Une nouvelle passerelle!",
        "KERGAN -- Super, Go! Go!",
        "NELI -- Partez en premier!",
    ]
)


def _analyze_sample(tmp_path: Path):
    script_path = tmp_path / "embarquement.txt"
    script_path.write_text(SAMPLE_SCRIPT_TEXT, encoding="utf-8")
    return analyze_script(script_path)


def _typed_texts(analyzed_script, line_index: int) -> list[tuple[Type, str]]:
    line_text = analyzed_script.loaded_script.lines[line_index].text
    return [
        (segment.element_type, line_text[segment.start : segment.end])
        for segment in analyzed_script.classified_lines[line_index].segments
    ]


def _correction(analyzed_script, line_index: int, start: int, end: int, element_type: Type) -> TypeCorrection:
    line_text = analyzed_script.loaded_script.lines[line_index].text
    return TypeCorrection(line_index, start, end, element_type, line_text)


def test_snap_range_trims_spaces_and_includes_brackets():
    inside_start = EXPLOSIONS_LINE.index("Explosions")
    assert snap_range_to_text(EXPLOSIONS_LINE, inside_start, len(EXPLOSIONS_LINE) - 1) == (0, len(EXPLOSIONS_LINE))
    assert snap_range_to_text("  Bonjour  ", 0, 11) == (2, 9)
    assert snap_range_to_text("a   b", 1, 4) is None


def test_indication_corrected_to_sound_design(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    assert _typed_texts(analyzed_script, 2) == [(Type.INDICATION, EXPLOSIONS_LINE)]

    corrected_script = apply_type_corrections(
        analyzed_script, [_correction(analyzed_script, 2, 0, len(EXPLOSIONS_LINE), Type.SOUND_DESIGN)]
    )

    assert _typed_texts(corrected_script, 2) == [(Type.SOUND_DESIGN, EXPLOSIONS_LINE)]
    assert not corrected_script.classified_lines[2].segments[0].is_doubtful
    assert _typed_texts(analyzed_script, 2) == [(Type.INDICATION, EXPLOSIONS_LINE)]  # original untouched


def test_snap_range_includes_every_direction_bracket():
    for line_text in ("<porte qui claque>", "{porte qui claque}", "[porte qui claque]"):
        assert snap_range_to_text(line_text, 1, len(line_text) - 1) == (0, len(line_text))


def test_correction_inside_dialog_splits_it(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    line_text = analyzed_script.loaded_script.lines[0].text
    start = line_text.index("Il y a")
    end = start + len("Il y a")

    corrected_script = apply_type_corrections(
        analyzed_script, [_correction(analyzed_script, 0, start, end, Type.MUSIC)]
    )

    assert _typed_texts(corrected_script, 0) == [
        (Type.CHARACTER, "NELI"),
        (Type.DIALOG, "Par ici! "),
        (Type.MUSIC, "Il y a"),
        (Type.DIALOG, " une navette prete a partir!"),
    ]


def test_later_correction_wins_and_reset_removes_it(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    corrections = [
        _correction(analyzed_script, 2, 0, len(EXPLOSIONS_LINE), Type.SOUND_DESIGN),
        _correction(analyzed_script, 2, 0, len(EXPLOSIONS_LINE), Type.MUSIC),
    ]

    assert _typed_texts(apply_type_corrections(analyzed_script, corrections), 2) == [(Type.MUSIC, EXPLOSIONS_LINE)]
    assert remove_corrections_overlapping(corrections, 2, 3, 5) == []


def test_json_round_trip_drops_corrections_of_changed_lines(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    lines = analyzed_script.loaded_script.lines
    kept_correction = _correction(analyzed_script, 2, 0, len(EXPLOSIONS_LINE), Type.SOUND_DESIGN)
    stale_correction = TypeCorrection(0, 0, 4, Type.MUSIC, "text that is not in the script anymore")

    saved_json = type_corrections_to_json([kept_correction, stale_correction])

    assert type_corrections_from_json(saved_json, lines) == [kept_correction]
    assert type_corrections_from_json([{"line_index": "oops"}], lines) == []
