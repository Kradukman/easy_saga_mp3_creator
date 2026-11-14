"""Read a script file and classify its content in one call."""

from pathlib import Path

from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.analysis.script_format_profile import detect_script_format_profile
from easy_saga.core.episode.script.analysis.script_line_classifier import classify_script_lines
from easy_saga.core.episode.script.loading.script_loader import load_script


def analyze_script(path: Path) -> AnalyzedScript:
    """Load a script, detect its writer's conventions and classify every line.

    Raises:
        UnsupportedScriptFormatError, OSError, ValueError: as `load_script`.
    """
    loaded_script = load_script(path)
    format_profile = detect_script_format_profile(loaded_script.lines)
    classified_lines, character_names = classify_script_lines(loaded_script.lines, format_profile)
    return AnalyzedScript(
        loaded_script=loaded_script,
        format_profile=format_profile,
        classified_lines=classified_lines,
        character_names=character_names,
    )
