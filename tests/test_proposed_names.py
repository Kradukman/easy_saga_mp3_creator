"""The names proposed while typing: this episode's first, then the other episodes' ones, each name once."""

from pathlib import Path

from easy_saga.core.episode.script.character_suggestions import ProjectNameKnowledge
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.proposed_names import (
    has_same_character_knowledge,
    list_proposed_character_names,
    list_proposed_place_names,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type

_KNOWLEDGE = ProjectNameKnowledge(
    line_counts=(("joe", 3, "Episode 2"), ("Neli", 1, "Episode 2")), place_names=("taverne", "Cave")
)


def _analyze(script_elements: list[ScriptElement]):
    return analyze_script_elements(script_elements, Path("Episode 1.fountain"))


def test_the_episode_characters_come_first_then_the_others_once():
    analyzed_script = _analyze([ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi.")])
    assert list_proposed_character_names(analyzed_script, _KNOWLEDGE) == ("Joe", "Neli")


def test_the_episode_places_come_first_then_the_others_once_brackets_ignored():
    analyzed_script = _analyze([ScriptElement(Type.PLACE, "[Taverne]"), ScriptElement(Type.PLACE, "Forêt")])
    assert list_proposed_place_names(analyzed_script, _KNOWLEDGE) == ("Taverne", "Forêt", "Cave")


def test_other_places_alone_keep_the_character_knowledge_the_same():
    assert has_same_character_knowledge(_KNOWLEDGE, ProjectNameKnowledge(line_counts=_KNOWLEDGE.line_counts))
    assert not has_same_character_knowledge(_KNOWLEDGE, ProjectNameKnowledge(place_names=_KNOWLEDGE.place_names))
