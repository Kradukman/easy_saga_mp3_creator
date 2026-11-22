"""The suggestions of the character review: similar names (typos or two characters), shared lines, group lines,
and what the other episodes know."""

from pathlib import Path

from character_identity_fixtures import _analyze_sample, _stats_by_name
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.episode.script.character_identity import (
    CharacterDecisions,
)
from easy_saga.core.episode.script.character_suggestions import (
    NameSimilarityVerdict,
    ProjectNameKnowledge,
    find_group_lines,
    find_shared_line_candidates,
    find_similar_name_pairs,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_overview import compute_character_stats, list_occurrences


def _find_similar_pairs_in(
    tmp_path: Path, script_lines: list[str], decisions: CharacterDecisions = CharacterDecisions()
):
    """{(frequent name, rare name): (verdict, direct replies)} of a small "Name - dialog" script."""
    script_path = tmp_path / "similar.txt"
    script_path.write_text("\n".join(script_lines), encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    similar_pairs = find_similar_name_pairs(analyzed_script, compute_character_stats(analyzed_script), decisions)
    return {(pair.first_name, pair.second_name): (pair.verdict, pair.direct_reply_count) for pair in similar_pairs}


def test_names_replying_to_each_other_are_two_characters(tmp_path: Path):
    script_lines = ["Coquelicot - Tu viens ?", "Coquelicod - Oui.", "Momo - Et moi ?"] * 3
    assert _find_similar_pairs_in(tmp_path, script_lines) == {
        ("Coquelicod", "Coquelicot"): (NameSimilarityVerdict.TWO_CHARACTERS, 3)
    }


def test_rare_name_is_proposed_once_as_a_typo_of_the_name_it_never_replies_to(tmp_path: Path):
    script_lines = ["Coquelicot - Tu viens ?", "Coquelicod - Oui.", "Jerefa - Allez."] * 3 + [
        "Coquelicot - Bonjour.",
        "Coqulicod - Salut.",  # replies to Coquelicot: not Coquelicot, so a typo of Coquelicod
        "Momo - Bon.",
    ]
    assert _find_similar_pairs_in(tmp_path, script_lines) == {
        ("Coquelicod", "Coqulicod"): (NameSimilarityVerdict.TYPO, 0),
        ("Coquelicot", "Coquelicod"): (NameSimilarityVerdict.TWO_CHARACTERS, 3),
    }


def test_a_direction_between_two_turns_is_not_a_reply(tmp_path: Path):
    common_lines = ["Momo - Bonjour.", "Lala - Salut.", "Joe - Hello."] * 3
    continued_after_a_direction = ["Joe - I don't know where I am.", "[squeaky noise]", "Joey - I heard something."]
    direct_reply = ["Joe - Anyone here ?", "Joey - Yes ?"]

    assert _find_similar_pairs_in(tmp_path, common_lines + continued_after_a_direction) == {
        ("Joe", "Joey"): (NameSimilarityVerdict.TYPO, 0)
    }
    assert _find_similar_pairs_in(tmp_path, common_lines + direct_reply) == {
        ("Joe", "Joey"): (NameSimilarityVerdict.TWO_CHARACTERS, 1)
    }


def test_frequent_names_that_never_reply_are_unsure(tmp_path: Path):
    script_lines = ["Dupont - Bonjour.", "Momo - Salut.", "Dupond - Coucou.", "Momo - Ah."] * 3
    assert _find_similar_pairs_in(tmp_path, script_lines) == {("Dupond", "Dupont"): (NameSimilarityVerdict.UNSURE, 0)}


def test_numbered_names_and_dismissed_pairs_are_not_proposed(tmp_path: Path):
    script_lines = [
        "Chimère 1 - Grr.",
        "Chimère 2 - Grr.",
        "Dupont - Bonjour.",
        "Momo - Salut.",
        "Dupond - Coucou.",
    ] * 3
    decisions = CharacterDecisions().with_dismissed_pair("Dupont", "Dupond")
    assert _find_similar_pairs_in(tmp_path, script_lines, decisions) == {}


def test_group_lines_suggest_the_characters_of_the_same_scene(tmp_path: Path):
    group_lines = find_group_lines(_analyze_sample(tmp_path), CharacterDecisions())

    assert [(group_line.scene_title, group_line.text) for group_line in group_lines] == [
        ("SEQUENCE 01", "Hourra !"),
        ("SEQUENCE 02", "Au revoir !"),
    ]
    assert group_lines[0].suggested_speakers == ("Dupond", "Joe", "Joe + Lala", "Lala")
    assert group_lines[1].suggested_speakers == ("Dupont", "Momo")


def test_chosen_group_speakers_get_the_line(tmp_path: Path):
    analyzed_script = _analyze_sample(tmp_path)
    group_line = find_group_lines(analyzed_script, CharacterDecisions())[1]
    line_text = analyzed_script.loaded_script.lines[group_line.line_index].text
    decisions = CharacterDecisions().with_line_speakers([(group_line.line_index, line_text, ("Dupont", "Momo"))])

    decided_script = _analyze_sample(tmp_path, decisions)

    assert len(find_group_lines(decided_script, decisions)) == 1  # only the first "Tous" left
    assert _stats_by_name(decided_script)["Momo"].spoken_line_count == 2
    assert "Au revoir !" in [
        occurrence.text for occurrence in list_occurrences(decided_script, {ScriptElementType.DIALOG}, "Dupont")
    ]


PROJECT_EPISODE_LINES = [
    "Neli - Par ici.",
    "Joe - Oui.",
    "Neli - Vite.",
    "Coquelicot - Moi aussi.",
    "Dupond - Je suis là.",
]


def _find_project_aware_pairs(tmp_path: Path, project_knowledge: ProjectNameKnowledge):
    script_path = tmp_path / "episode_2.txt"
    script_path.write_text("\n".join(PROJECT_EPISODE_LINES * 3), encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    character_stats = compute_character_stats(analyzed_script)
    return find_similar_name_pairs(analyzed_script, character_stats, CharacterDecisions(), project_knowledge)


def test_a_typo_of_a_character_from_another_episode_is_proposed(tmp_path: Path):
    project_knowledge = ProjectNameKnowledge(line_counts=(("Coquelicod", 40, "Episode 1"),))

    similar_pairs = _find_project_aware_pairs(tmp_path, project_knowledge)

    coquelicot_pair = next(pair for pair in similar_pairs if pair.second_name == "Coquelicot")
    assert (coquelicot_pair.first_name, coquelicot_pair.known_from_episode) == ("Coquelicod", "Episode 1")
    assert coquelicot_pair.verdict == NameSimilarityVerdict.UNSURE  # 3 lines here: not just a slip


def test_a_name_frequent_in_other_episodes_is_not_called_a_typo(tmp_path: Path):
    script_path = tmp_path / "episode_2.txt"
    script_path.write_text(
        "\n".join(
            ["Dupont - Bonjour.", "Momo - Salut.", "Dupont - Encore.", "Dupont - Moi.", "Momo - Ok.", "Dupond - Là."]
        ),
        encoding="utf-8",
    )
    analyzed_script = analyze_script(script_path)
    character_stats = compute_character_stats(analyzed_script)

    alone_pairs = find_similar_name_pairs(analyzed_script, character_stats, CharacterDecisions())
    project_pairs = find_similar_name_pairs(
        analyzed_script,
        character_stats,
        CharacterDecisions(),
        ProjectNameKnowledge(line_counts=(("Dupond", 30, "Episode 1"),)),
    )

    assert alone_pairs[0].verdict == NameSimilarityVerdict.TYPO
    assert project_pairs[0].verdict == NameSimilarityVerdict.UNSURE
    assert (project_pairs[0].first_name, project_pairs[0].first_line_count) == ("Dupond", 31)


def test_a_merge_made_in_another_episode_is_proposed_first(tmp_path: Path):
    project_knowledge = ProjectNameKnowledge(
        line_counts=(("Coquelicod", 40, "Episode 1"),),
        merged_names=(("Coquelicot", "Coquelicod", "Episode 1"),),
    )

    similar_pairs = _find_project_aware_pairs(tmp_path, project_knowledge)

    first_pair = similar_pairs[0]
    assert first_pair.verdict == NameSimilarityVerdict.KNOWN_ELSEWHERE
    assert (first_pair.first_name, first_pair.second_name, first_pair.known_from_episode) == (
        "Coquelicod",
        "Coquelicot",
        "Episode 1",
    )
    assert [pair.second_name for pair in similar_pairs].count("Coquelicot") == 1


def test_pairs_said_different_in_another_episode_are_not_proposed(tmp_path: Path):
    project_knowledge = ProjectNameKnowledge(
        line_counts=(("Coquelicod", 40, "Episode 1"),), dismissed_pairs=(("Coquelicod", "Coquelicot"),)
    )

    similar_pairs = _find_project_aware_pairs(tmp_path, project_knowledge)

    assert not any(pair.second_name == "Coquelicot" for pair in similar_pairs)


def test_shared_line_parts_take_the_spelling_of_other_episodes():
    candidates = find_shared_line_candidates(("joe + LALA", "Joe"), CharacterDecisions(), other_episode_names=("Lala",))

    assert candidates[0].suggested_parts == ("Joe", "Lala")
