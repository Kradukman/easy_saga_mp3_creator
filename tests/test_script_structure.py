"""Tests for the script structure: speeches, their relations, and what each direction applies to."""

from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.character_identity import CharacterDecisions, apply_character_decisions
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.script_elements import (
    ScriptElement,
    analyze_script_elements,
    build_script_elements,
    list_element_source_positions,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.script_line import ScriptLine
from easy_saga.core.episode.script.script_structure import (
    IndicationTarget,
    ScriptPosition,
    SpeechRelation,
    StructureDecisions,
    build_script_structure,
    find_speech_at_line,
    list_directions_during,
    reanchor_structure_decisions,
    remap_structure_decisions,
    structure_decisions_from_json,
    structure_decisions_to_json,
    with_current_line_texts,
)

SCRIPT_ELEMENTS = [
    ScriptElement(Type.MUSIC, "Thème de l'évasion"),  # 0
    ScriptElement(Type.CHARACTER, "Neli"),  # 1
    ScriptElement(Type.INDICATION, "surprise", is_in_speech=True),  # 2
    ScriptElement(Type.DIALOG, "Par ici !"),  # 3
    ScriptElement(Type.CHARACTER, "Joe"),  # 4
    ScriptElement(Type.DIALOG, "Oui !"),  # 5
    ScriptElement(Type.CHARACTER, "Lala"),  # 6
    ScriptElement(Type.DIALOG, "Hein ?"),  # 7
    ScriptElement(Type.INDICATION, "Après avoir couru après le bus, Neli est épuisée"),  # 8
    ScriptElement(Type.CHARACTER, "Neli"),  # 9
    ScriptElement(Type.DIALOG, "Ouf."),  # 10
]


def _build_analyzed_script() -> AnalyzedScript:
    return apply_character_decisions(
        analyze_script_elements(SCRIPT_ELEMENTS, Path("ep1.fountain")), CharacterDecisions()
    )


def test_speeches_are_owned_by_their_characters_and_reply_by_default():
    structure = build_script_structure(_build_analyzed_script(), StructureDecisions())

    assert [
        (speech.first_line_index, speech.last_line_index, speech.character_names) for speech in structure.speeches
    ] == [
        (1, 3, ("Neli",)),
        (4, 5, ("Joe",)),
        (6, 7, ("Lala",)),
        (9, 10, ("Neli",)),
    ]
    assert all(speech.relation == SpeechRelation.REPLY for speech in structure.speeches)
    assert find_speech_at_line(structure, 5).character_names == ("Joe",)
    assert find_speech_at_line(structure, 8) is None


def test_indications_target_the_character_inside_a_speech_and_the_production_between():
    structure = build_script_structure(_build_analyzed_script(), StructureDecisions())

    indications = [direction for direction in structure.directions if direction.element_type == Type.INDICATION]
    assert (indications[0].target, indications[0].character_names) == (IndicationTarget.CHARACTER, ("Neli",))
    assert (indications[1].target, indications[1].character_names) == (IndicationTarget.PRODUCTION, ())


def test_user_decisions_set_simultaneous_and_interjection_speeches_and_retarget_an_indication():
    analyzed_script = _build_analyzed_script()
    script_lines = analyzed_script.loaded_script.lines
    decisions = (
        StructureDecisions()
        .with_speech_relation(4, script_lines[4].text, SpeechRelation.SIMULTANEOUS)
        .with_speech_relation(6, script_lines[6].text, SpeechRelation.INTERJECTION)
        .with_indication_target(2, script_lines[2].text, 0, IndicationTarget.PRODUCTION)
    )

    structure = build_script_structure(analyzed_script, decisions)

    joe_speech, lala_speech = structure.speeches[1], structure.speeches[2]
    assert (joe_speech.relation, joe_speech.related_speech_index) == (SpeechRelation.SIMULTANEOUS, 0)
    assert (lala_speech.relation, lala_speech.related_speech_index) == (SpeechRelation.INTERJECTION, 1)
    assert structure.directions[1].target == IndicationTarget.PRODUCTION
    assert structure.directions[1].character_names == ()


def test_a_music_cue_can_last_over_several_dialogs():
    analyzed_script = _build_analyzed_script()
    script_lines = analyzed_script.loaded_script.lines
    decisions = StructureDecisions().with_direction_span(0, script_lines[0].text, 0, 7, script_lines[7].text)

    structure = build_script_structure(analyzed_script, decisions)

    music_cue = structure.directions[0]
    assert music_cue.span_start == ScriptPosition(0, 0)
    assert music_cue.span_end == ScriptPosition(7, len(script_lines[7].text))
    speeches_with_music = [
        speech for speech in structure.speeches if music_cue in list_directions_during(structure, speech)
    ]
    assert [speech.character_names for speech in speeches_with_music] == [("Neli",), ("Joe",), ("Lala",)]


def test_decisions_survive_json_and_are_dropped_when_their_line_changed():
    analyzed_script = _build_analyzed_script()
    script_lines = analyzed_script.loaded_script.lines
    decisions = (
        StructureDecisions()
        .with_speech_relation(4, script_lines[4].text, SpeechRelation.SIMULTANEOUS)
        .with_direction_span(0, script_lines[0].text, 0, 7, script_lines[7].text)
    )

    assert structure_decisions_from_json(structure_decisions_to_json(decisions), script_lines) == decisions
    changed_elements = [*SCRIPT_ELEMENTS[:4], ScriptElement(Type.CHARACTER, "Joseph"), *SCRIPT_ELEMENTS[5:]]
    changed_lines = analyze_script_elements(changed_elements, Path("ep1.fountain")).loaded_script.lines
    reloaded_decisions = structure_decisions_from_json(structure_decisions_to_json(decisions), changed_lines)
    assert reloaded_decisions.speech_relations == ()
    assert reloaded_decisions.direction_spans == decisions.direction_spans


def test_reply_and_reset_remove_the_decisions():
    decisions = StructureDecisions().with_speech_relation(4, "Joe", SpeechRelation.SIMULTANEOUS)
    decisions = decisions.with_direction_span(0, "Thème", 0, 7, "Hein ?")

    decisions = decisions.with_speech_relation(4, "Joe", SpeechRelation.REPLY).with_direction_span(0, "Thème", 0, None)

    assert decisions == StructureDecisions()


def test_decisions_follow_the_text_when_an_imported_script_is_first_edited(tmp_path: Path):
    script_path = tmp_path / "ep1.txt"
    script_path.write_text(
        "\n".join(
            [
                "[Musique de poursuite]",
                "NELI -- Par ici ! (surprise) Vite !",
                "JOE -- Oui.",
                "NELI -- On y va.",
                "JOE -- Attends.",
                "NELI -- Encore.",
                "JOE -- Go.",
            ]
        ),
        encoding="utf-8",
    )
    imported_script = apply_character_decisions(analyze_script(script_path), CharacterDecisions())
    imported_lines = imported_script.loaded_script.lines
    inline_indication_start = imported_lines[1].text.index("(surprise)")
    decisions = (
        StructureDecisions()
        .with_speech_relation(2, imported_lines[2].text, SpeechRelation.INTERJECTION)
        .with_indication_target(1, imported_lines[1].text, inline_indication_start, IndicationTarget.PRODUCTION)
        .with_direction_span(0, imported_lines[0].text, 0, 2, imported_lines[2].text)
    )
    imported_structure = build_script_structure(imported_script, decisions)
    script_elements = build_script_elements(imported_script)
    edited_script = apply_character_decisions(
        analyze_script_elements(script_elements, script_path), CharacterDecisions()
    )

    remapped_decisions = remap_structure_decisions(
        decisions, list_element_source_positions(imported_script), edited_script.loaded_script.lines
    )
    edited_structure = build_script_structure(edited_script, remapped_decisions)

    assert [speech.relation for speech in edited_structure.speeches] == [
        speech.relation for speech in imported_structure.speeches
    ]
    assert [direction.target for direction in edited_structure.directions] == [
        direction.target for direction in imported_structure.directions
    ]
    music_cue = edited_structure.directions[0]
    assert [
        speech.character_names
        for speech in edited_structure.speeches
        if music_cue in list_directions_during(edited_structure, speech)
    ] == [
        ("NELI",),
        ("JOE",),
    ]


def test_decisions_follow_their_line_when_a_line_is_inserted_above():
    analyzed_script = _build_analyzed_script()
    old_lines = analyzed_script.loaded_script.lines
    decisions = StructureDecisions().with_speech_relation(4, old_lines[4].text, SpeechRelation.SIMULTANEOUS)
    decisions = decisions.with_direction_span(0, old_lines[0].text, 0, 7, old_lines[7].text)
    edited_elements = [ScriptElement(Type.SCENE, "Scène 1"), *SCRIPT_ELEMENTS]
    new_lines = analyze_script_elements(edited_elements, Path("ep1.fountain")).loaded_script.lines

    reanchored_decisions = reanchor_structure_decisions(decisions, old_lines, new_lines)

    assert [decision[0] for decision in reanchored_decisions.speech_relations] == [5]
    assert [(decision[0], decision[3]) for decision in reanchored_decisions.direction_spans] == [(1, 8)]


def test_decisions_take_the_texts_of_renamed_lines():
    decisions = StructureDecisions().with_speech_relation(1, "TYFUS", SpeechRelation.SIMULTANEOUS)
    lines = (ScriptLine(text="SEQUENCE 01"), ScriptLine(text="TYFIUS"))

    assert with_current_line_texts(decisions, lines).speech_relations == ((1, "TYFIUS", SpeechRelation.SIMULTANEOUS),)
