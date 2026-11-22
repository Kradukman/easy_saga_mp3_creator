"""Fixtures of test_recording_setups.py, shared with the test files its tests moved to (not tests)."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.core.project.project_characters import (
    sync_project_characters,
)
from easy_saga.core.project.project_model import Project, build_empty_episode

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
