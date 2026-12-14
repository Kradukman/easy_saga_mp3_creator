"""Read a script file and classify its content in one call."""

from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.script.analysis.paragraph_joining import has_wrapped_lines, join_wrapped_lines
from easy_saga.core.episode.script.analysis.script_format_profile import detect_script_format_profile
from easy_saga.core.episode.script.analysis.script_line_classifier import classify_script_lines
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.loading.script_loader import load_script

# Bumped when the rules type lines differently: an episode saved with older rules is classified again when opened
# (2: the glossary recognises sound design and places; 3: "<…>" is a direction, like "(…)"; 4: "Voix off" is a name,
# a minor character's speech may open the body, a short speech right after a name is not another name; 5: "{…}" in
# a dialog is a direction, like the other brackets).
RULES_VERSION = 5


def analyze_script(path: Path) -> AnalyzedScript:
    """Load a script, detect its writer's conventions, join its wrapped lines and classify every line.

    The conventions are found again once the lines are paragraphs: the body start may move up.

    Raises:
        UnsupportedScriptFormatError, OSError, ValueError: as `load_script`.
    """
    loaded_script = load_script(path)
    format_profile = detect_script_format_profile(loaded_script.lines)
    if has_wrapped_lines(loaded_script.lines):
        joined_lines = join_wrapped_lines(loaded_script.lines, format_profile)
        loaded_script = replace(loaded_script, lines=joined_lines)
        format_profile = detect_script_format_profile(joined_lines)
    classified_lines, character_names = classify_script_lines(loaded_script.lines, format_profile)
    return AnalyzedScript(
        loaded_script=loaded_script,
        format_profile=format_profile,
        classified_lines=classified_lines,
        character_names=character_names,
    )


def classify_again(analyzed_script: AnalyzedScript) -> AnalyzedScript:
    """The same lines, their conventions found again and typed by the current rules (a saved episode analysed with
    older ones): the body start may have moved."""
    format_profile = detect_script_format_profile(analyzed_script.loaded_script.lines)
    classified_lines, character_names = classify_script_lines(analyzed_script.loaded_script.lines, format_profile)
    return replace(
        analyzed_script,
        format_profile=format_profile,
        classified_lines=classified_lines,
        character_names=character_names,
    )
