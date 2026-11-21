"""Detect the writer's conventions of a script before classifying its lines.

Each character cue style is tried on the whole script. A style scores only the
cues whose name appears at least `_MIN_CUES_PER_REAL_CHARACTER` times: a casting
list ("Tyfus : Siridius", each name once) or a title therefore scores nothing,
while real characters, who speak again and again, make their style win.
"""

from collections import Counter
from dataclasses import dataclass

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.analysis.character_cue_parsing import (
    INLINE_SEPARATORS,
    CharacterCue,
    CharacterCueStyle,
    parse_character_cue,
)
from easy_saga.core.episode.script.script_line import ScriptLine
from easy_saga.core.episode.script.analysis.script_line_markers import (
    find_multiline_direction_lines,
    is_scene_heading,
    looks_like_direction,
)

_MIN_CUES_PER_REAL_CHARACTER = 3
# (style, inline separator) pairs tried on the script, in tie-break order.
_CANDIDATE_CUE_CONVENTIONS = [
    (CharacterCueStyle.NAME_LINE_WITH_COLON, ""),
    (CharacterCueStyle.CENTERED_NAME_LINE, ""),
    (CharacterCueStyle.UPPERCASE_NAME_LINE, ""),
] + [(CharacterCueStyle.INLINE, separator) for separator in INLINE_SEPARATORS]


@dataclass(frozen=True)
class ScriptFormatProfile:
    """The conventions used by the writer of one script.

    Attributes:
        cue_style: How the speaking character is marked.
        inline_separator: Name/dialog separator for the INLINE style (": ", " - "...), else "".
        body_start_line_index: First line of the play itself; lines above are front matter.
    """

    cue_style: CharacterCueStyle
    inline_separator: str = ""
    body_start_line_index: int = 0


def detect_script_format_profile(lines: tuple[ScriptLine, ...]) -> ScriptFormatProfile:
    """Find the cue convention that explains the most repeated character names."""
    if any(script_line.source_element_type for script_line in lines):
        return ScriptFormatProfile(cue_style=CharacterCueStyle.NATIVE)
    best_score = 0
    best_profile = ScriptFormatProfile(cue_style=CharacterCueStyle.NONE)
    for cue_style, inline_separator in _CANDIDATE_CUE_CONVENTIONS:
        cues_by_line_index = _find_all_cues(lines, cue_style, inline_separator)
        name_counts = Counter(name_key(cue.name) for cue in cues_by_line_index.values())
        repeated_names = {name for name, count in name_counts.items() if count >= _MIN_CUES_PER_REAL_CHARACTER}
        score = sum(name_counts[name] for name in repeated_names)
        if score > best_score:
            best_score = score
            body_start = _find_body_start(lines, cues_by_line_index, repeated_names)
            best_profile = ScriptFormatProfile(cue_style, inline_separator, body_start)
    return best_profile


def _find_all_cues(
    lines: tuple[ScriptLine, ...], cue_style: CharacterCueStyle, inline_separator: str
) -> dict[int, CharacterCue]:
    """Parse every line with one convention; return the cues found, by line index.

    For the INLINE style only cues with dialog on the same line count: a name alone
    ("Tyfus :") belongs to a name-line convention, even if INLINE also accepts it.
    Lines inside a direction written over several paragraphs hold no cue.
    """
    direction_line_indexes = find_multiline_direction_lines(lines)
    cues_by_line_index = {}
    for line_index in range(len(lines)):
        if line_index in direction_line_indexes:
            continue
        cue = parse_character_cue(lines, line_index, cue_style, inline_separator)
        if cue is None:
            continue
        if cue_style == CharacterCueStyle.INLINE and cue.dialog_start is None:
            continue
        cues_by_line_index[line_index] = cue
    return cues_by_line_index


def _find_body_start(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue], repeated_names: set[str]
) -> int:
    """First cue of a real character, moved up over the cues, headings and directions just above it.

    Cues of minor characters (who speak less than 3 times) may come first: they are part of the body too.
    """
    first_cue_index = min(
        line_index for line_index, cue in cues_by_line_index.items() if name_key(cue.name) in repeated_names
    )
    body_start = first_cue_index
    for line_index in range(first_cue_index - 1, -1, -1):
        script_line = lines[line_index]
        if script_line.is_blank:
            continue
        # Centered lines above the first cue are title and credits, not directions.
        is_direction_above_body = looks_like_direction(script_line) and not script_line.is_centered
        is_cue_of_minor_character = line_index in cues_by_line_index
        if not (is_scene_heading(script_line) or is_direction_above_body or is_cue_of_minor_character):
            break
        body_start = line_index
    return body_start
