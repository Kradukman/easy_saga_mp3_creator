"""Tests for character decisions: typo merges, shared lines, group lines."""

from pathlib import Path

from character_identity_fixtures import _analyze_sample, _stats_by_name
from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
    character_decisions_from_json,
    character_decisions_to_json,
    is_group_name,
)
from easy_saga.core.episode.script.character_suggestions import (
    find_shared_line_candidates,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_overview import CharacterStats, list_occurrences


def _stats(name: str, line_count: int) -> CharacterStats:
    return CharacterStats(name, line_count, 0, "")


def test_merge_sums_the_lines_under_the_kept_name(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path, CharacterDecisions().with_merge("Dupond", "Dupont"))

    stats_by_name = _stats_by_name(analyzed_script)

    assert "Dupond" not in analyzed_script.character_names
    assert stats_by_name["Dupont"].spoken_line_count == 4
    assert stats_by_name["Dupont"].first_scene_title == "SEQUENCE 01"


def test_split_gives_the_shared_line_to_each_character(tmp_path: Path):
    unsplit_script = _analyze_sample(tmp_path)
    assert [
        (candidate.name, candidate.suggested_parts)
        for candidate in find_shared_line_candidates(unsplit_script.character_names, CharacterDecisions())
    ] == [("Joe + Lala", ("Joe", "Lala"))]

    analyzed_script = _analyze_sample(tmp_path, CharacterDecisions().with_split("Joe + Lala", ("Joe", "Lala")))

    stats_by_name = _stats_by_name(analyzed_script)
    assert "Joe + Lala" not in analyzed_script.character_names
    assert stats_by_name["Joe"].spoken_line_count == 3 and stats_by_name["Lala"].spoken_line_count == 3
    for speaker_name in ("Joe", "Lala"):
        spoken_texts = [
            occurrence.text
            for occurrence in list_occurrences(analyzed_script, {ScriptElementType.DIALOG}, speaker_name)
        ]
        assert "Oh no, not that !" in spoken_texts


def test_split_parts_follow_merges(tmp_path: Path):
    decisions = CharacterDecisions().with_merge("Lala", "Lalou").with_split("Joe + Lala", ("Joe", "Lala"))
    analyzed_script = _analyze_sample(tmp_path, decisions)

    assert "Lala" not in analyzed_script.character_names
    lalous_lines = [
        occurrence.text for occurrence in list_occurrences(analyzed_script, {ScriptElementType.DIALOG}, "Lalou")
    ]
    assert "Oh no, not that !" in lalous_lines  # the line of "Joe + Lala": Lala's part is Lalou's now


def test_group_names_built_in_and_added_by_the_user():
    decisions = CharacterDecisions().with_group_name("Les gardes")
    for group_name in ("Tous", "Tout le monde", "TOUT LE GROUPE", "Everyone", "Les gardes"):
        assert is_group_name(group_name, decisions)
    assert not is_group_name("Joe", decisions)


def test_json_round_trip_and_stale_group_choice_dropped(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    lines = analyzed_script.loaded_script.lines
    decisions = (
        CharacterDecisions()
        .with_merge("Dupond", "Dupont")
        .with_split("Joe + Lala", ("Joe", "Lala"))
        .with_dismissed_pair("Joe", "Momo")
        .with_group_name("Les gardes")
        .with_line_speakers([(6, lines[6].text, ("Joe",)), (14, "a line that changed", ("Momo",))])
    )

    reloaded_decisions = character_decisions_from_json(character_decisions_to_json(decisions), lines)

    assert reloaded_decisions.merged_names == decisions.merged_names
    assert reloaded_decisions.split_names == decisions.split_names
    assert reloaded_decisions.dismissed_similar_pairs == (("Joe", "Momo"),)
    assert reloaded_decisions.group_names == ("Les gardes",)
    assert reloaded_decisions.line_speakers == ((6, lines[6].text, ("Joe",)),)
    assert character_decisions_from_json({"merged_names": "oops"}, lines) == CharacterDecisions()


# ----- Suggestions that use the other episodes of the project ----------------------
