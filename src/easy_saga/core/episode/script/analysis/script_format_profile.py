"""Detect the writer's conventions of a script before classifying its lines.

Each character cue style is tried on the whole script. A style scores only the
cues whose name appears at least `MIN_CUES_PER_REAL_CHARACTER` times: a casting
list ("Tyfus : Siridius", each name once) or a title therefore scores nothing,
while real characters, who speak again and again, make their style win.
"""

from collections import Counter
from dataclasses import dataclass

from easy_saga.core.episode.script.analysis.character_cue_parsing import (
    INLINE_SEPARATORS,
    CharacterCue,
    CharacterCueStyle,
    parse_character_cue,
)
from easy_saga.core.episode.script.analysis.cue_filtering import (
    MIN_CUES_PER_REAL_CHARACTER,
    find_main_names,
    keep_real_cues,
)
from easy_saga.core.episode.script.analysis.script_line_markers import (
    find_multiline_direction_lines,
    is_scene_heading,
    looks_like_direction,
)
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_line import ScriptLine

# A minor character's speech above the first main cue (the opening "Voix Off"): at most this many lines.
_LARGEST_MINOR_SPEECH_LINES = 4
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
        repeated_names = {name for name, count in name_counts.items() if count >= MIN_CUES_PER_REAL_CHARACTER}
        score = sum(name_counts[name] for name in repeated_names)
        if score > best_score:
            best_score = score
            body_start = _find_body_start(lines, keep_real_cues(lines, cues_by_line_index))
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


def _find_body_start(lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue]) -> int:
    """First cue of a real character, moved up over the cues, headings and directions just above it.

    Cues of minor characters (who speak less than 3 times) may come first, with their speech: they are part of the
    body too ("Voix Off" telling the story before the hero's first line).
    """
    main_names = find_main_names(cues_by_line_index)
    first_cue_index = min(
        (line_index for line_index, cue in cues_by_line_index.items() if name_key(cue.name) in main_names),
        default=min(cues_by_line_index, default=0),
    )
    minor_speech_lines = _find_minor_speech_lines(lines, cues_by_line_index, main_names)
    body_start = first_cue_index
    for line_index in range(first_cue_index - 1, -1, -1):
        script_line = lines[line_index]
        if script_line.is_blank:
            continue
        # Centered lines above the first cue are title and credits, not directions.
        is_direction_above_body = looks_like_direction(script_line) and not script_line.is_centered
        is_cue_of_minor_character = line_index in cues_by_line_index
        is_minor_speech = line_index in minor_speech_lines
        if not (
            is_scene_heading(script_line) or is_direction_above_body or is_cue_of_minor_character or is_minor_speech
        ):
            break
        body_start = line_index
    return body_start


def _find_minor_speech_lines(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue], main_names: set[str]
) -> set[int]:
    """The lines said under each name-only cue: the next lines with text, until a blank line or another cue.

    They must be laid out like the main characters' speeches (centered or not): the credits centered under a title
    in a script whose dialogs are not are no speech.
    """
    speeches_are_centered = _are_main_speeches_centered(lines, cues_by_line_index, main_names)
    speech_lines = set()
    for cue_line_index, cue in cues_by_line_index.items():
        if cue.dialog_start is not None:
            continue
        speech_end = min(cue_line_index + 1 + _LARGEST_MINOR_SPEECH_LINES, len(lines))
        for line_index in range(cue_line_index + 1, speech_end):
            script_line = lines[line_index]
            if script_line.is_blank or line_index in cues_by_line_index:
                break
            if script_line.is_centered != speeches_are_centered:
                break
            speech_lines.add(line_index)
    return speech_lines


def _are_main_speeches_centered(
    lines: tuple[ScriptLine, ...], cues_by_line_index: dict[int, CharacterCue], main_names: set[str]
) -> bool:
    """True when most first lines said under the main characters' name-only cues are centered."""
    centered_counts = Counter(
        lines[cue_line_index + 1].is_centered
        for cue_line_index, cue in cues_by_line_index.items()
        if cue.dialog_start is None and name_key(cue.name) in main_names and cue_line_index + 1 < len(lines)
    )
    return centered_counts[True] > centered_counts[False]
