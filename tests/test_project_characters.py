"""Tests for the global characters: one per saga character, whatever the episodes call them."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.character_suggestions import NameSimilarityVerdict
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.project.project_actors import (
    with_actor_added,
    with_character_actor,
)
from easy_saga.core.project.project_characters import (
    find_other_character,
    find_project_character,
    find_similar_project_characters,
    list_character_appearances,
    list_highlight_colors,
    list_project_name_knowledge,
    map_actor_ids_by_speaker,
    sync_project_characters,
    with_character_changed,
    with_character_highlight_color,
    with_character_renamed,
    with_characters_merged,
    with_similar_characters_dismissed,
)
from easy_saga.core.project.project_model import Project, build_empty_episode
from easy_saga.core.project.recording_setups import (
    with_setup_created,
)
from project_actors_fixtures import _build_project as _build_cast_project
from recording_setups_fixtures import _build_project as _build_setups_project


def _build_episode(title: str, speeches: list[tuple[str, str]]):
    script_elements = []
    for character_name, dialog_text in speeches:
        script_elements += [ScriptElement(Type.CHARACTER, character_name), ScriptElement(Type.DIALOG, dialog_text)]
    analyzed_script = analyze_script_elements(script_elements, Path(f"{title}.fountain"))
    return replace(build_empty_episode(title), rule_based_script=analyzed_script, automatic_script=analyzed_script)


def _build_project() -> Project:
    first_episode = _build_episode("Episode 1", [("Neli", "Par ici !"), ("Joe", "Oui."), ("Neli", "Vite.")])
    second_episode = _build_episode("Episode 2", [("NELI", "Encore moi."), ("Tous", "Hourra !")])
    return Project(name="Saga", episodes=(first_episode, second_episode))


def test_a_character_coming_back_in_another_episode_is_one_character():
    project = sync_project_characters(_build_project())

    assert sorted(character.name for character in project.characters) == ["Joe", "Neli"]
    neli = find_project_character(project.characters, "NELI")
    appearances = list_character_appearances(project)[neli.character_id]
    assert [(appearance.episode_title, appearance.spoken_line_count) for appearance in appearances] == [
        ("Episode 1", 2),
        ("Episode 2", 1),
    ]


def test_renaming_keeps_the_link_with_the_scripts():
    project = sync_project_characters(_build_project())
    neli = find_project_character(project.characters, "Neli")

    project = with_character_changed(project, neli.character_id, "Néli la sorcière", "Jeune sorcière colérique")

    renamed_neli = find_project_character(project.characters, "NELI")
    assert (renamed_neli.name, renamed_neli.description) == ("Néli la sorcière", "Jeune sorcière colérique")
    assert len(list_character_appearances(project)[renamed_neli.character_id]) == 2
    assert sync_project_characters(project).characters == project.characters


def test_merging_two_characters_keeps_both_names_and_descriptions():
    project = sync_project_characters(_build_project())
    neli = find_project_character(project.characters, "Neli")
    joe = find_project_character(project.characters, "Joe")
    project = with_character_changed(project, neli.character_id, "Neli", "Jeune sorcière")
    project = with_character_changed(project, joe.character_id, "Joe", "Son frère")
    project = with_character_highlight_color(project, "Joe", "#123456")

    project = with_characters_merged(project, neli.character_id, joe.character_id)

    assert [character.name for character in project.characters] == ["Neli"]
    merged_neli = find_project_character(project.characters, "Joe")
    assert merged_neli.description == "Jeune sorcière\nSon frère"
    assert merged_neli.highlight_color == "#123456"  # Neli had none: Joe's is kept
    appearances = list_character_appearances(project)[neli.character_id]
    assert [appearance.script_name for appearance in appearances] == ["Joe", "Neli", "NELI"]


def test_characters_without_episode_or_description_are_dropped():
    project = sync_project_characters(_build_project())
    joe = find_project_character(project.characters, "Joe")
    project = with_character_changed(project, joe.character_id, "Joe", "")

    project_without_episode_1 = sync_project_characters(project.without_episode(project.episodes[0].episode_id))

    assert [character.name for character in project_without_episode_1.characters] == ["Neli"]


def _build_typo_project() -> Project:
    first_episode = _build_episode(
        "Episode 1", [("Coquelicod", "Bonjour."), ("Joe", "Salut."), ("Coquelicod", "Ça va ?"), ("Joe", "Oui.")]
    )
    second_episode = _build_episode("Episode 2", [("Coquelicot", "Me revoilà."), ("Joe", "Super.")])
    return sync_project_characters(Project(name="Saga", episodes=(first_episode, second_episode)))


def test_each_episode_knows_the_names_of_the_other_episodes_only():
    project = _build_typo_project()
    first_episode, second_episode = project.episodes

    knowledge_by_episode_id = list_project_name_knowledge(project)

    second_knowledge = knowledge_by_episode_id[second_episode.episode_id]
    assert sorted(second_knowledge.line_counts) == [("Coquelicod", 2, "Episode 1"), ("Joe", 2, "Episode 1")]
    first_knowledge = knowledge_by_episode_id[first_episode.episode_id]
    assert sorted(first_knowledge.line_counts) == [("Coquelicot", 1, "Episode 2"), ("Joe", 1, "Episode 2")]


def test_each_episode_knows_the_places_of_the_other_episodes_only():
    first_episode, second_episode, third_episode = (
        _build_episode_with_places("Episode 1", ["[Taverne]", "Forêt"]),
        _build_episode_with_places("Episode 2", ["taverne", "Cave"]),
        _build_episode_with_places("Episode 3", ["Port"]),
    )
    project = Project(name="Saga", episodes=(first_episode, second_episode, third_episode))

    knowledge_by_episode_id = list_project_name_knowledge(project)

    assert knowledge_by_episode_id[first_episode.episode_id].place_names == ("taverne", "Cave", "Port")
    assert knowledge_by_episode_id[third_episode.episode_id].place_names == ("Taverne", "Forêt", "Cave")


def _build_episode_with_places(title: str, place_lines: list[str]):
    script_elements = [ScriptElement(Type.PLACE, place_line) for place_line in place_lines]
    analyzed_script = analyze_script_elements(script_elements, Path(f"{title}.fountain"))
    return replace(build_empty_episode(title), rule_based_script=analyzed_script, automatic_script=analyzed_script)


def test_similar_global_characters_across_episodes_are_proposed():
    project = _build_typo_project()
    appearances_by_id = list_character_appearances(project)

    similar_pairs = find_similar_project_characters(project, appearances_by_id)

    assert [(pair.first_name, pair.second_name, pair.verdict) for pair in similar_pairs] == [
        ("Coquelicod", "Coquelicot", NameSimilarityVerdict.TYPO)
    ]
    assert similar_pairs[0].known_from_episode == "Episode 2"


def test_global_characters_replying_to_each_other_are_two_characters():
    episode = _build_episode("Episode 1", [("Dupont", "Bonjour."), ("Dupond", "Bonjour."), ("Dupont", "Ah.")])
    project = sync_project_characters(Project(name="Saga", episodes=(episode,)))

    similar_pairs = find_similar_project_characters(project, list_character_appearances(project))

    assert similar_pairs[0].verdict == NameSimilarityVerdict.TWO_CHARACTERS


def test_characters_said_different_are_not_proposed_again_anywhere():
    project = with_similar_characters_dismissed(_build_typo_project(), "Coquelicot", "Coquelicod")

    assert find_similar_project_characters(project, list_character_appearances(project)) == []
    second_knowledge = list_project_name_knowledge(project)[project.episodes[1].episode_id]
    assert ("Coquelicod", "Coquelicot") in second_knowledge.dismissed_pairs


def test_a_global_merge_is_proposed_in_the_episode_that_has_both_names():
    episode = _build_episode("Episode 1", [("Neli", "Bonjour."), ("Joe", "Oui."), ("Nelly", "Salut.")])
    project = sync_project_characters(Project(name="Saga", episodes=(episode,)))
    neli = find_project_character(project.characters, "Neli")
    project = with_characters_merged(
        project, neli.character_id, find_project_character(project.characters, "Nelly").character_id
    )

    knowledge = list_project_name_knowledge(project)[episode.episode_id]

    assert ("Neli", "Nelly") in knowledge.same_character_names


def test_names_written_with_or_without_accents_are_one_character():
    episode = _build_episode("Episode 1", [("Neli", "Bonjour."), ("Joe", "Oui."), ("Néli", "Salut.")])
    project = sync_project_characters(Project(name="Saga", episodes=(episode,)))

    assert find_project_character(project.characters, "Néli") == find_project_character(project.characters, "Neli")


def test_a_character_highlight_color_is_found_by_any_of_its_script_names():
    project = sync_project_characters(_build_project())

    colored_project = with_character_highlight_color(project, "NELI", "#ff0000")

    assert list_highlight_colors(colored_project, ("Neli", "NELI", "Joe")) == {"Neli": "#ff0000", "NELI": "#ff0000"}
    assert list_highlight_colors(with_character_highlight_color(colored_project, "Neli", ""), ("Neli",)) == {}


def test_coloring_an_unknown_name_adds_a_global_character():
    colored_project = with_character_highlight_color(Project(name="Saga"), "Lala", "#00ff00")

    assert list_highlight_colors(colored_project, ("Lala",)) == {"Lala": "#00ff00"}


def test_a_renamed_character_keeps_its_id_and_color():
    project = with_character_highlight_color(sync_project_characters(_build_project()), "Neli", "#ff0000")
    neli_id = find_project_character(project.characters, "Neli").character_id

    renamed_project = with_character_renamed(project, "Neli", "Nelia")

    nelia = find_project_character(renamed_project.characters, "Nelia")
    assert (nelia.character_id, nelia.name, nelia.highlight_color) == (neli_id, "Nelia", "#ff0000")
    assert find_project_character(renamed_project.characters, "Neli") is None


def test_renaming_onto_another_character_merges_them():
    project = sync_project_characters(_build_project())
    joe_id = find_project_character(project.characters, "Joe").character_id

    assert find_other_character(project, "Neli", "JOE").character_id == joe_id
    assert find_other_character(project, "Neli", "NELI") is None  # only the case changes
    merged_project = with_character_renamed(project, "Neli", "Joe")

    assert [character.name for character in merged_project.characters] == ["Joe"]
    assert merged_project.characters[0].character_id == joe_id


def test_a_script_name_no_episode_uses_any_more_is_forgotten():
    project = sync_project_characters(_build_project())
    ids_by_name = {character.name: character.character_id for character in project.characters}
    merged_project = with_characters_merged(project, ids_by_name["Neli"], ids_by_name["Joe"])
    assert find_project_character(sync_project_characters(merged_project).characters, "Joe").name == "Neli"

    without_joe = replace(merged_project, episodes=(_build_episode("Episode 1", [("Neli", "Seule.")]),))

    assert find_project_character(sync_project_characters(without_joe).characters, "Joe") is None


def test_each_speaker_of_a_script_gets_the_actor_of_its_character():
    project = sync_project_characters(_build_project())
    neli = find_project_character(project.characters, "Neli")
    project = with_character_actor(project, neli.character_id, "pomme")

    casting = map_actor_ids_by_speaker(project.characters, ["NELI", "Joe", "Inconnu"])

    assert casting == {"NELI": "pomme", "Joe": "", "Inconnu": ""}  # by any of its names; not cast; not known


def test_merging_characters_keeps_an_actor():
    project, alice_id = with_actor_added(_build_cast_project(), "Alice")
    project = with_character_actor(project, "ch_2", alice_id)

    project = with_characters_merged(project, "ch_1", "ch_2")

    assert project.characters[0].actor_id == alice_id


def test_merging_characters_keeps_their_setups(tmp_path: Path):
    project = _build_setups_project(tmp_path)
    jerefa_id = find_project_character(project.characters, "Jerefa").character_id
    olrich_id = find_project_character(project.characters, "Olrich").character_id
    project = with_setup_created(project, olrich_id, "radio", "Radio")

    project = with_characters_merged(project, jerefa_id, olrich_id)

    assert [setup.name for setup in find_project_character(project.characters, "Jerefa").recording_setups] == ["Radio"]
