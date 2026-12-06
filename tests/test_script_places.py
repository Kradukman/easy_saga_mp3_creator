"""The places of a script: its place lines grouped by name (case, accents and brackets ignored), and matched by name."""

from pathlib import Path

from easy_saga.core.episode.montage.script_places import (
    ScriptPlace,
    build_place_key,
    list_places,
    match_place,
    read_place_name,
)
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType


def test_the_same_place_written_twice_is_one_place_with_its_lines():
    script_elements = [
        ScriptElement(ScriptElementType.PLACE, "[Taverne]"),
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "Hi."),
        ScriptElement(ScriptElementType.PLACE, "Forêt"),
        ScriptElement(ScriptElementType.PLACE, "taverne"),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))

    places = list_places(analyzed_script)

    assert [(place.key, place.name, len(place.line_indexes)) for place in places] == [
        ("taverne", "Taverne", 2),  # the first spelling, without its brackets
        ("foret", "Forêt", 1),
    ]


def test_a_track_or_container_is_matched_to_a_place_by_its_name():
    places = (ScriptPlace("pont d atterrissage", "Pont d'atterrissage", (1,)), ScriptPlace("foret", "Forêt", (5,)))

    assert build_place_key("[Pont d'Atterrissage]") == "pont d atterrissage"
    assert match_place("FORET", places) == places[1]
    assert match_place("Reverb Pont d'atterrissage", places) == places[0]  # the place's name inside it
    assert match_place("Container", places) is None


def test_a_place_line_gives_its_name_without_its_framing():
    assert read_place_name(" [Ambiance taverne] ") == "Ambiance taverne"
    assert read_place_name("[Amb") == "Amb"
