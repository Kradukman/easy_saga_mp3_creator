from pathlib import Path

from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import EpisodeFormatting
from easy_saga.core.project.episode_state import EpisodeScriptState
from easy_saga.core.project.project_model import Episode


def _build_state() -> EpisodeScriptState:
    script_elements = [
        ScriptElement(Type.CHARACTER, "JOE"),
        ScriptElement(Type.DIALOG, "Bonjour."),
        ScriptElement(Type.INDICATION, "Il sort."),
        ScriptElement(Type.CHARACTER, "JOEY"),
        ScriptElement(Type.DIALOG, "Oui."),
    ]
    analyzed_script = analyze_script_elements(script_elements, Path("Episode 1.fountain"))
    return EpisodeScriptState(Episode("episode-1", "Episode 1", analyzed_script, analyzed_script, is_text_edited=True))


def test_the_corrected_script_follows_the_corrections():
    state = _build_state()

    state.set_corrections(state.type_corrections, CharacterDecisions().with_merge("JOEY", "JOE"))

    assert state.corrected_script.character_names == ("JOE",)
    assert state.get_line_lookup().list_speakers([3]) == ["JOE"]


def test_a_type_change_is_a_correction_and_a_reset_removes_it():
    state = _build_state()

    changed_corrections = state.with_types_changed([(2, 0, 8)], Type.SOUND_DESIGN)
    state.set_corrections(changed_corrections, state.character_decisions)

    assert state.corrected_script.classified_lines[2].segments[0].element_type == Type.SOUND_DESIGN
    assert state.with_types_reset([(2, 0, 8)]) == []


def test_typed_text_becomes_the_analysis_and_forgets_the_merges_of_gone_names():
    state = _build_state()
    state.set_corrections(state.type_corrections, CharacterDecisions().with_merge("JOEY", "JOE"))

    state.set_edited_elements([ScriptElement(Type.CHARACTER, "JOE"), ScriptElement(Type.DIALOG, "Salut.")], {})

    assert state.is_text_edited and state.type_corrections == []
    assert state.character_decisions.merged_names == ()


def test_the_saved_episode_has_the_state_and_what_the_tab_holds():
    state = _build_state()

    saved_episode = state.to_episode("bbc_radio", "/tmp/export.fountain", EpisodeFormatting())

    assert (saved_episode.episode_id, saved_episode.page_layout_key, saved_episode.export_path) == (
        "episode-1",
        "bbc_radio",
        "/tmp/export.fountain",
    )
    assert saved_episode.automatic_script is state.automatic_script
