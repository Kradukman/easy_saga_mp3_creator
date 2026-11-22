"""Tests for the recording setups of a character: markers, suggestions and the user's decisions."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.project.project_characters import (
    find_project_character,
    summarize_episodes,
    sync_project_characters,
    with_characters_merged,
)
from easy_saga.core.project.project_actors import with_actor_added, with_character_actor
from easy_saga.core.project.project_model import Project, build_empty_episode
from easy_saga.core.project.recording_setups import (
    list_character_lines,
    list_episode_recording_setups,
    list_lines_of_characters,
    normalize_marker,
    suggest_recording_setups,
    with_marker_added_to_setup,
    with_marker_as_staging,
    with_setup_created,
    with_setup_removed,
)
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script

# Centered-name convention is not available in plain text: the inline convention carries the qualifiers.
SCRIPT_TEXT = "\n".join(
    [
        "Jerefa VO -- Bienvenue.",
        "Olrich -- Salut.",
        "Jerefa -- Bonjour.",
        "Olrich -- Ca va ?",
        "Jerefa VO -- Encore moi.",
        "Olrich -- Ok.",
        "Jerefa (au téléphone) -- Allo ?",
        "Olrich -- Oui.",
        "Jerefa, essoufflée -- J'arrive.",
        "Olrich -- Bien.",
        "Jerefa V.O. -- Fin.",
    ]
)


def _build_project(tmp_path: Path) -> Project:
    script_path = tmp_path / "episode.txt"
    script_path.write_text(SCRIPT_TEXT, encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    episode = replace(
        build_empty_episode("Episode 1"),
        rule_based_script=analyzed_script,
        automatic_script=analyzed_script,
        is_text_edited=False,
    )
    return sync_project_characters(Project(name="Saga", episodes=(episode,)))


def _list_jerefa_lines(project: Project):
    jerefa = find_project_character(project.characters, "Jerefa")
    return jerefa, list_character_lines(project, jerefa, summarize_episodes(project))


def test_markers_are_normalized():
    assert normalize_marker("(V.O.)") == "vo"
    assert normalize_marker("Au Téléphone,") == "au telephone"


def test_the_lines_of_a_character_carry_their_markers(tmp_path: Path):
    _jerefa, jerefa_lines = _list_jerefa_lines(_build_project(tmp_path))

    assert [character_line.markers for character_line in jerefa_lines] == [
        ("vo",),
        (),
        ("vo",),
        ("au telephone",),
        ("essoufflee",),
        ("vo",),
    ]
    assert jerefa_lines[0].dialog_text == "Bienvenue."


def test_repeated_markers_and_setup_words_are_suggested(tmp_path: Path):
    jerefa, jerefa_lines = _list_jerefa_lines(_build_project(tmp_path))

    suggestions = suggest_recording_setups(jerefa, jerefa_lines)

    assert [(suggestion.marker, suggestion.line_count) for suggestion in suggestions] == [
        ("vo", 3),
        ("au telephone", 1),
    ]
    assert suggestions[0].shown_text == "VO"


def test_a_created_setup_is_given_to_its_lines_and_no_longer_suggested(tmp_path: Path):
    project = _build_project(tmp_path)
    jerefa = find_project_character(project.characters, "Jerefa")

    project = with_setup_created(project, jerefa.character_id, "vo", "VO")
    jerefa, jerefa_lines = _list_jerefa_lines(project)

    vo_setup = jerefa.recording_setups[0]
    assert [character_line.setup_id for character_line in jerefa_lines] == [
        vo_setup.setup_id,
        "",
        vo_setup.setup_id,
        "",
        "",
        vo_setup.setup_id,
    ]
    assert [suggestion.marker for suggestion in suggest_recording_setups(jerefa, jerefa_lines)] == ["au telephone"]


def test_staging_markers_and_extra_markers_of_a_setup(tmp_path: Path):
    project = _build_project(tmp_path)
    jerefa_id = find_project_character(project.characters, "Jerefa").character_id
    project = with_setup_created(project, jerefa_id, "vo", "VO")
    setup_id = find_project_character(project.characters, "Jerefa").recording_setups[0].setup_id

    project = with_marker_as_staging(project, jerefa_id, "au telephone")
    project = with_marker_added_to_setup(project, jerefa_id, setup_id, "essoufflee")
    jerefa, jerefa_lines = _list_jerefa_lines(project)

    assert suggest_recording_setups(jerefa, jerefa_lines) == []
    assert jerefa_lines[4].setup_id == setup_id
    project = with_setup_removed(project, jerefa_id, setup_id)
    jerefa, jerefa_lines = _list_jerefa_lines(project)
    assert [suggestion.marker for suggestion in suggest_recording_setups(jerefa, jerefa_lines)] == ["vo"]


def test_merging_characters_keeps_their_setups(tmp_path: Path):
    project = _build_project(tmp_path)
    jerefa_id = find_project_character(project.characters, "Jerefa").character_id
    olrich_id = find_project_character(project.characters, "Olrich").character_id
    project = with_setup_created(project, olrich_id, "radio", "Radio")

    project = with_characters_merged(project, jerefa_id, olrich_id)

    assert [setup.name for setup in find_project_character(project.characters, "Jerefa").recording_setups] == ["Radio"]


def test_each_episode_gets_its_own_lines_and_the_saga_wide_suggestions(tmp_path: Path):
    project = _build_project(tmp_path)
    second_episode = replace(project.episodes[0], episode_id="ep_second", title="Episode 2")
    project = replace(project, episodes=(project.episodes[0], second_episode))
    summaries = summarize_episodes(project)
    project, alice_id = with_actor_added(project, "Alice")
    project = with_character_actor(project, find_project_character(project.characters, "Jerefa").character_id, alice_id)
    jerefa = find_project_character(project.characters, "Jerefa")

    lines_by_character_id = list_lines_of_characters(project, project.characters, summaries)
    setups_by_episode_id = list_episode_recording_setups(project, lines_by_character_id)

    second_setups = setups_by_episode_id["ep_second"]
    assert {line.episode_id for line in second_setups.lines_by_character_id[jerefa.character_id]} == {"ep_second"}
    assert len(second_setups.lines_by_character_id[jerefa.character_id]) == 6
    vo_suggestion = second_setups.suggestions_by_character_id[jerefa.character_id][0]
    assert (vo_suggestion.marker, vo_suggestion.line_count) == ("vo", 6)  # both episodes
    assert jerefa in second_setups.characters  # with its actor: the rushes' linking reads the casting there
