"""An episode saved with older typing rules is typed again when opened (its user's corrections kept)."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import RULES_VERSION, analyze_script, classify_again
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.project.project_model import build_corrected_script, build_empty_episode
from easy_saga.core.project.project_storage import episode_from_json, episode_to_json

SCRIPT_LINES = ["NELI -- Par ici !", "[porte]", "KERGAN -- Vite !", "(il hésite)", "NELI -- Go."]


def _saved_with_old_rules(tmp_path: Path, is_text_edited: bool = False) -> dict:
    """An episode as an older version saved it: "[porte]" was a doubtful indication, no rules version."""
    script_path = tmp_path / "ep.txt"
    script_path.write_text("\n".join(SCRIPT_LINES), encoding="utf-8")
    analyzed_script = analyze_script(script_path)
    lines = analyzed_script.loaded_script.lines
    episode = replace(
        build_empty_episode("Episode 1"),
        rule_based_script=analyzed_script,
        automatic_script=analyzed_script,
        is_text_edited=is_text_edited,
        type_corrections=(TypeCorrection(3, 0, len(lines[3].text), Type.MUSIC, lines[3].text),),
    )
    episode_json = episode_to_json(episode)
    assert episode_json["rules_version"] == RULES_VERSION
    del episode_json["rules_version"]
    for json_line in episode_json["rule_based_analysis"]["classified_lines"]:
        for json_segment in json_line["segments"]:  # [start, end, type, rule, is_doubtful]
            if json_segment[2] == Type.SOUND_DESIGN.value:
                json_segment[2] = Type.INDICATION.value
    return episode_json


def _type_of_line(analyzed_script, line_index: int) -> Type:
    return analyzed_script.classified_lines[line_index].segments[0].element_type


def test_an_old_episode_is_typed_again_with_its_corrections(tmp_path):
    episode = episode_from_json(_saved_with_old_rules(tmp_path))
    assert _type_of_line(episode.rule_based_script, 1) == Type.SOUND_DESIGN  # "[porte]": the glossary hears a door
    corrected_script = build_corrected_script(episode)
    assert _type_of_line(corrected_script, 3) == Type.MUSIC  # the user's correction stays


def test_an_edited_text_keeps_its_types(tmp_path):
    episode = episode_from_json(_saved_with_old_rules(tmp_path, is_text_edited=True))
    assert _type_of_line(episode.rule_based_script, 1) == Type.INDICATION


def test_typing_again_finds_the_body_start_again(tmp_path):
    script_path = tmp_path / "ep.txt"
    script_path.write_text("\n".join(SCRIPT_LINES + ["KERGAN -- Encore ?", "NELI -- Oui.", "KERGAN -- Bon."]), "utf-8")
    analyzed_script = analyze_script(script_path)
    old_profile = replace(analyzed_script.format_profile, body_start_line_index=2)

    typed_again = classify_again(replace(analyzed_script, format_profile=old_profile))

    assert typed_again.format_profile.body_start_line_index == 0
    assert typed_again.classified_lines[0].speaker_names == ("NELI",)
