"""The names the script editor proposes while a line is typed: this episode's first, then the other episodes' ones.

A Character line proposes characters' names (compared by `name_key`), a Place line places' names (compared by
`build_place_key`: brackets left out). The other episodes' names come from the project (`ProjectNameKnowledge`).
"""

from easy_saga.core.episode.montage.script_places import build_place_key, list_places
from easy_saga.core.episode.script.character_suggestions import ProjectNameKnowledge
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.name_matching import add_missing_names


def list_proposed_character_names(
    analyzed_script: AnalyzedScript, project_knowledge: ProjectNameKnowledge
) -> tuple[str, ...]:
    """The episode's characters, then the other episodes' ones."""
    other_names = (name for name, _line_count, _episode_title in project_knowledge.line_counts)
    return add_missing_names(analyzed_script.character_names, other_names)


def list_proposed_place_names(
    analyzed_script: AnalyzedScript, project_knowledge: ProjectNameKnowledge
) -> tuple[str, ...]:
    """The episode's places, then the other episodes' ones."""
    place_names = tuple(place.name for place in list_places(analyzed_script))
    return add_missing_names(place_names, project_knowledge.place_names, key=build_place_key)


def has_same_character_knowledge(knowledge: ProjectNameKnowledge, other_knowledge: ProjectNameKnowledge) -> bool:
    """Whether the two say the same about characters (their places may differ)."""
    return knowledge.line_counts == other_knowledge.line_counts and (
        knowledge.merged_names,
        knowledge.dismissed_pairs,
        knowledge.same_character_names,
    ) == (other_knowledge.merged_names, other_knowledge.dismissed_pairs, other_knowledge.same_character_names)
