"""Join back the lines a file wrapped out of one paragraph (PDF, hard-wrapped text).

The readers only see the page: they mark a line `continues_previous_line` when it looks wrapped
(it fills the previous line up to the margin). A paragraph that happens to fill its line looks the
same, so the writer's conventions decide: a wrapped-looking line that starts a new element (the cue
of a character who speaks elsewhere too, a heading, a note, a whole-line direction "[BOM]") stays
its own line. It keeps its mark, and the classifier leaves it "to check".
"""

from collections import Counter
from dataclasses import replace

from easy_saga.core.episode.script.analysis.character_cue_parsing import (
    INLINE_SEPARATORS,
    CharacterCue,
    CharacterCueStyle,
    parse_character_cue,
)
from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.analysis.script_line_markers import (
    is_enclosed_direction,
    is_scene_heading,
    is_writer_note,
)
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_line import ScriptLine

_OPENING_BRACKETS = ("(", "[", "{", "<")
# Same threshold as the format profile: a real character speaks at least this many times.
_MIN_CUES_OF_A_SPEAKING_CHARACTER = 3
# Styles where a cue is found in the text itself (the others give no cue to check).
_TEXT_CUE_STYLES = (
    CharacterCueStyle.NAME_LINE_WITH_COLON,
    CharacterCueStyle.CENTERED_NAME_LINE,
    CharacterCueStyle.UPPERCASE_NAME_LINE,
    CharacterCueStyle.INLINE,
)


def has_wrapped_lines(lines: tuple[ScriptLine, ...]) -> bool:
    """True if a reader marked at least one line as wrapped out of the previous one."""
    return any(script_line.continues_previous_line for script_line in lines)


def join_wrapped_lines(lines: tuple[ScriptLine, ...], profile: ScriptFormatProfile) -> tuple[ScriptLine, ...]:
    """Return the lines with every wrapped line joined to the one before, unless it starts a new element."""
    known_cue_names = _find_cue_names_of_unwrapped_lines(lines, profile)
    joined_lines: list[ScriptLine] = []
    for line_index, script_line in enumerate(lines):
        is_joined = (
            joined_lines
            and script_line.continues_previous_line
            and not joined_lines[-1].is_blank
            and not _starts_new_element(lines, line_index, profile, known_cue_names)
            and not _is_name_only_cue(lines, line_index - 1, profile)
        )
        if is_joined:
            joined_lines[-1] = joined_lines[-1].joined_with(script_line)
        else:
            joined_lines.append(script_line)
    return tuple(joined_lines)


def _find_cue_names_of_unwrapped_lines(lines: tuple[ScriptLine, ...], profile: ScriptFormatProfile) -> set[str]:
    """Names of the characters who surely speak: cued on a line that is its own paragraph, or cued often.

    Only such a name makes a wrapped-looking line a cue: "Vador attaque : …" in the middle of a
    paragraph reads like a cue, but Vador never speaks. In a hard-wrapped text, a character's cues
    may all follow a full line (all marked): speaking again and again still makes them a character.
    """
    sure_cue_names = set()
    cue_counts: Counter = Counter()
    for line_index, script_line in enumerate(lines):
        cue = _parse_cue(lines, line_index, profile)
        if cue is None:
            continue
        cue_counts[name_key(cue.name)] += 1
        if not script_line.continues_previous_line:
            sure_cue_names.add(name_key(cue.name))
    often_cued_names = {name for name, count in cue_counts.items() if count >= _MIN_CUES_OF_A_SPEAKING_CHARACTER}
    return sure_cue_names | often_cued_names


def _starts_new_element(
    lines: tuple[ScriptLine, ...], line_index: int, profile: ScriptFormatProfile, known_cue_names: set[str]
) -> bool:
    """True if the line opens something of its own: a known character's cue, a heading, a note, a direction."""
    script_line = lines[line_index]
    if is_scene_heading(script_line) or is_writer_note(script_line) or _is_bracketed_direction(script_line):
        return True
    cue = _parse_cue(lines, line_index, profile)
    if cue is not None and name_key(cue.name) in known_cue_names:
        return True
    return _starts_with_known_name(lines, line_index, known_cue_names)


def _starts_with_known_name(lines: tuple[ScriptLine, ...], line_index: int, known_cue_names: set[str]) -> bool:
    """True for "Thuna : Mme Eva" (a cast list line) when Thuna speaks in the script, whatever its cue style."""
    for separator in INLINE_SEPARATORS:
        cue = parse_character_cue(lines, line_index, CharacterCueStyle.INLINE, separator)
        if cue is not None and name_key(cue.name) in known_cue_names:
            return True
    return False


def _is_bracketed_direction(script_line: ScriptLine) -> bool:
    """True for "[BOM]" or "(il part)" alone on the line.

    An italic line is not enough: the end of a wrapped italic direction is italic too.
    """
    stripped_text = script_line.text.lstrip()
    return stripped_text[:1] in _OPENING_BRACKETS and is_enclosed_direction(replace(script_line, is_italic=False))


def _is_name_only_cue(lines: tuple[ScriptLine, ...], line_index: int, profile: ScriptFormatProfile) -> bool:
    """True if the line is a character name alone: its dialog is the next line, not more of the name."""
    cue = _parse_cue(lines, line_index, profile)
    return cue is not None and cue.dialog_start is None


def _parse_cue(lines: tuple[ScriptLine, ...], line_index: int, profile: ScriptFormatProfile) -> CharacterCue | None:
    """The cue of the line with the profile's convention, or None."""
    if profile.cue_style not in _TEXT_CUE_STYLES or line_index < 0:
        return None
    return parse_character_cue(lines, line_index, profile.cue_style, profile.inline_separator)
