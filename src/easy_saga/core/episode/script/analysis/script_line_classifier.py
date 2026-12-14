"""Classify every line of a script into typed segments, using its format profile.

Rules, from the most reliable to the least:
1. lines above the body start are front matter (title, credits, casting);
2. writer's notes ("// …") and scene headings;
3. native element types stored in the file (Final Draft);
4. character cues of the detected convention, with their qualifiers and inline dialog;
5. lines of a direction written over several paragraphs ("[On voit…" … "…canap’]");
6. lines inside a dialog block (from a cue to the next blank line). With inline cues, a paragraph
   after the speech without a cue goes on with it, but this is less sure: "to check";
7. anything else is a direction: indication, sound design or music.
Inside dialog, "(…)" and "[…]" parts are directions too.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace

from easy_saga.core.episode.script.analysis.character_cue_parsing import (
    CharacterCue,
    CharacterCueStyle,
    parse_character_cue,
)
from easy_saga.core.episode.script.analysis.cue_filtering import keep_real_cues
from easy_saga.core.episode.script.analysis.direction_classification import classify_direction_text
from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.analysis.script_line_markers import (
    DIRECTION_ENCLOSURES,
    find_multiline_direction_lines,
    is_enclosed_direction,
    is_scene_heading,
    is_writer_note,
)
from easy_saga.core.episode.script.classified_script import ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_line import ScriptLine

# "(whispering)", "[door creaks]", "{laughs}" or "<thud>" inside a dialog line: one alternative per bracket pair.
_INLINE_DIRECTION_PATTERN = re.compile(
    "|".join(
        f"{re.escape(opening)}[^{re.escape(closing)}]*{re.escape(closing)}"
        for opening, closing in DIRECTION_ENCLOSURES.items()
    )
)
# Final Draft / Fountain element types that are not handled as cue or dialog.
_NATIVE_TYPES_BY_FDX_TYPE = {
    "Scene Heading": ScriptElementType.SCENE,
    "Parenthetical": ScriptElementType.INDICATION,
    "Transition": ScriptElementType.INDICATION,
    "Shot": ScriptElementType.INDICATION,
    # Fountain files written by this app type every direction explicitly.
    "Indication": ScriptElementType.INDICATION,
    "Sound Design": ScriptElementType.SOUND_DESIGN,
    "Music": ScriptElementType.MUSIC,
    "Place": ScriptElementType.PLACE,
    "Note": ScriptElementType.NOTE,
}
# Native types that can be part of a speech (under a character); the others end it.
_NATIVE_SPEECH_TYPES = {"Parenthetical", "Indication", "Sound Design", "Music", "Place"}
# Native types that only say "a paragraph of text": headings and notes are still recognized in them.
_UNTYPED_NATIVE_TYPES = {"", "Action", "General"}


# Rule name of a paragraph taken as more of the speech above it (inline cues); the AI may review it.
DIALOG_CONTINUATION_RULE_NAME = "dialog_continuation"


@dataclass
class _DialogBlockState:
    """Who is speaking while reading the lines of a speech.

    Attributes:
        speaker_key: Identity key of the speaker, "" outside a speech.
        has_dialog_started: The speech has a dialog line: a blank line now ends it.
        is_inline_speech: The speech started on its cue line ("Trubli - Hum…"): the next paragraphs only
            probably go on with it.
        direction_line_indexes: Lines of the directions written over several paragraphs.
    """

    speaker_key: str = ""
    has_dialog_started: bool = False
    is_inline_speech: bool = False
    direction_line_indexes: frozenset[int] = frozenset()


def classify_script_lines(
    lines: tuple[ScriptLine, ...], profile: ScriptFormatProfile
) -> tuple[tuple[ClassifiedLine, ...], tuple[str, ...]]:
    """Classify all lines; return them with the sorted display names of the characters."""
    direction_line_indexes = frozenset(find_multiline_direction_lines(lines))
    cues_by_line_index = _find_cues_in_body(lines, profile, direction_line_indexes)
    if profile.cue_style == CharacterCueStyle.NATIVE:
        display_names_by_key = _choose_native_display_names(lines)
    else:
        display_names_by_key = _choose_display_names(cues_by_line_index.values())
    dialog_block = _DialogBlockState(direction_line_indexes=direction_line_indexes)
    classified_lines = []
    for line_index, script_line in enumerate(lines):
        segments, speaker_key = _classify_line(
            script_line, line_index, profile, cues_by_line_index.get(line_index), dialog_block
        )
        speaker_name = display_names_by_key.get(speaker_key, "")
        speaker_names = (speaker_name,) if speaker_name else ()
        classified_lines.append(ClassifiedLine(line_index, tuple(segments), speaker_name, speaker_names))
    character_names = tuple(sorted(display_names_by_key.values(), key=str.casefold))
    return tuple(classified_lines), character_names


def _find_cues_in_body(
    lines: tuple[ScriptLine, ...], profile: ScriptFormatProfile, direction_line_indexes: frozenset[int]
) -> dict[int, CharacterCue]:
    """Parse the character cues of the script body with the profile's convention, keeping the real ones."""
    if profile.cue_style in (CharacterCueStyle.NONE, CharacterCueStyle.NATIVE):
        return {}
    cues_by_line_index = {}
    for line_index in range(profile.body_start_line_index, len(lines)):
        script_line = lines[line_index]
        if is_writer_note(script_line) or is_scene_heading(script_line) or line_index in direction_line_indexes:
            continue
        cue = parse_character_cue(lines, line_index, profile.cue_style, profile.inline_separator)
        if cue is not None:
            cues_by_line_index[line_index] = cue
    return keep_real_cues(lines, cues_by_line_index)


def _choose_display_names(cues: Iterable[CharacterCue]) -> dict[str, str]:
    """For each character, keep the most frequent spelling ("Mike Powel" over "Mike powel")."""
    spellings_by_key: dict[str, Counter] = {}
    for cue in cues:
        spellings_by_key.setdefault(name_key(cue.name), Counter())[cue.name] += 1
    return {key: spellings.most_common(1)[0][0] for key, spellings in spellings_by_key.items()}


def _choose_native_display_names(lines: tuple[ScriptLine, ...]) -> dict[str, str]:
    """Display names of the characters of a file that types its lines (Final Draft, Fountain)."""
    spellings_by_key: dict[str, Counter] = {}
    for script_line in lines:
        if script_line.source_element_type == "Character" and script_line.text.strip():
            character_name = script_line.text.strip()
            spellings_by_key.setdefault(name_key(character_name), Counter())[character_name] += 1
    return {key: spellings.most_common(1)[0][0] for key, spellings in spellings_by_key.items()}


def _classify_line(
    script_line: ScriptLine,
    line_index: int,
    profile: ScriptFormatProfile,
    cue: CharacterCue | None,
    dialog_block: _DialogBlockState,
) -> tuple[list[ClassifiedSegment], str]:
    """Return the segments of one line and the identity key of its speaker ("" if none)."""
    if script_line.is_blank:
        # A blank line ends a speech (block style once dialog started; always in Fountain).
        if dialog_block.has_dialog_started or profile.cue_style == CharacterCueStyle.NATIVE:
            dialog_block.speaker_key = ""
        return [], ""
    is_typed_by_file = profile.cue_style == CharacterCueStyle.NATIVE and (
        script_line.source_element_type not in _UNTYPED_NATIVE_TYPES
    )
    if is_typed_by_file:
        return _classify_native_line(script_line, dialog_block)
    if line_index < profile.body_start_line_index:
        return [_whole_line(script_line, _front_matter_or_note(script_line), "front_matter")], ""
    if is_writer_note(script_line):
        return [_whole_line(script_line, ScriptElementType.NOTE, "note")], ""
    if is_scene_heading(script_line):
        dialog_block.speaker_key = ""
        return [_whole_line(script_line, ScriptElementType.SCENE, "heading")], ""
    if profile.cue_style == CharacterCueStyle.NATIVE:
        return _classify_native_line(script_line, dialog_block)
    if line_index in dialog_block.direction_line_indexes:
        dialog_block.speaker_key = ""
        return [_direction_segment(script_line.text, 0, len(script_line.text), "direction_paragraphs")], ""
    if cue is not None:
        return _classify_cue_line(script_line, cue, profile, dialog_block)
    if dialog_block.is_inline_speech and _ends_inline_speech(script_line):
        dialog_block.speaker_key = ""
    if dialog_block.speaker_key:
        return _classify_dialog_block_line(script_line, dialog_block)
    return [_direction_segment(script_line.text, 0, len(script_line.text), "direction")], ""


def _ends_inline_speech(script_line: ScriptLine) -> bool:
    """A whole-line direction ("[pas]") or a line without words ("…") is not more of an inline speech."""
    has_letters = any(character.isalpha() for character in script_line.text)
    return is_enclosed_direction(script_line) or not has_letters


def _classify_cue_line(
    script_line: ScriptLine, cue: CharacterCue, profile: ScriptFormatProfile, dialog_block: _DialogBlockState
) -> tuple[list[ClassifiedSegment], str]:
    """Character name, its qualifiers as indications, then the inline dialog if any."""
    speaker_key = name_key(cue.name)
    segments = [ClassifiedSegment(*cue.name_span, ScriptElementType.CHARACTER, f"cue_{profile.cue_style.value}")]
    segments += [
        ClassifiedSegment(*qualifier_span, ScriptElementType.INDICATION, "cue_qualifier")
        for qualifier_span in cue.qualifier_spans
    ]
    dialog_block.speaker_key = speaker_key
    if cue.dialog_start is not None:
        segments += _split_dialog_text(script_line.text, cue.dialog_start, len(script_line.text))
        # Inline: the speech may go on in the next paragraphs, until a blank line.
        dialog_block.has_dialog_started = True
        dialog_block.is_inline_speech = True
    else:
        # Block style: the next lines are this character's dialog.
        dialog_block.has_dialog_started = False
        dialog_block.is_inline_speech = False
    return segments, speaker_key


def _classify_dialog_block_line(
    script_line: ScriptLine, dialog_block: _DialogBlockState
) -> tuple[list[ClassifiedSegment], str]:
    """A line under a cue: dialog, or a whole-line direction such as "(sighs)"."""
    dialog_block.has_dialog_started = True
    if is_enclosed_direction(script_line):
        return [
            _direction_segment(script_line.text, 0, len(script_line.text), "direction_in_dialog")
        ], dialog_block.speaker_key
    dialog_segments = _split_dialog_text(script_line.text, 0, len(script_line.text))
    if dialog_block.is_inline_speech:
        dialog_segments = [_mark_as_continuation(segment) for segment in dialog_segments]
    return dialog_segments, dialog_block.speaker_key


def _mark_as_continuation(segment: ClassifiedSegment) -> ClassifiedSegment:
    """A dialog part of a paragraph without its own cue: probably the same speech, to check."""
    if segment.element_type != ScriptElementType.DIALOG:
        return segment
    return replace(segment, rule_name=DIALOG_CONTINUATION_RULE_NAME, is_doubtful=True)


def _classify_native_line(
    script_line: ScriptLine, dialog_block: _DialogBlockState
) -> tuple[list[ClassifiedSegment], str]:
    """Use the element type stored in the file (Final Draft)."""
    native_type = script_line.source_element_type
    if native_type == "Character":
        dialog_block.speaker_key = name_key(script_line.text)
        return [_whole_line(script_line, ScriptElementType.CHARACTER, "native")], dialog_block.speaker_key
    if native_type == "Dialogue":
        return _split_dialog_text(script_line.text, 0, len(script_line.text)), dialog_block.speaker_key
    if native_type in _NATIVE_TYPES_BY_FDX_TYPE:
        if native_type not in _NATIVE_SPEECH_TYPES:
            dialog_block.speaker_key = ""
        return [_whole_line(script_line, _NATIVE_TYPES_BY_FDX_TYPE[native_type], "native")], dialog_block.speaker_key
    dialog_block.speaker_key = ""
    return [_direction_segment(script_line.text, 0, len(script_line.text), "native_action")], ""


def _split_dialog_text(line_text: str, start: int, end: int) -> list[ClassifiedSegment]:
    """Dialog segments, with their bracketed parts ("(…)", "{…}"…: `DIRECTION_ENCLOSURES`) classified as directions."""
    segments = []
    dialog_start = start
    for direction_match in _INLINE_DIRECTION_PATTERN.finditer(line_text, start, end):
        segments += _dialog_segment_if_not_blank(line_text, dialog_start, direction_match.start())
        segments.append(
            _direction_segment(
                line_text, direction_match.start(), direction_match.end(), "inline_direction", is_standalone=False
            )
        )
        dialog_start = direction_match.end()
    segments += _dialog_segment_if_not_blank(line_text, dialog_start, end)
    return segments


def _dialog_segment_if_not_blank(line_text: str, start: int, end: int) -> list[ClassifiedSegment]:
    """A DIALOG segment trimmed of surrounding spaces, or nothing if only spaces."""
    text_part = line_text[start:end]
    if not text_part.strip():
        return []
    trimmed_start = start + len(text_part) - len(text_part.lstrip())
    trimmed_end = start + len(text_part.rstrip())
    return [ClassifiedSegment(trimmed_start, trimmed_end, ScriptElementType.DIALOG, "dialog")]


def _direction_segment(
    line_text: str, start: int, end: int, rule_name: str, is_standalone: bool = True
) -> ClassifiedSegment:
    """A segment typed as indication, sound design or music from its keywords."""
    direction_type, is_doubtful = classify_direction_text(line_text[start:end], is_standalone)
    return ClassifiedSegment(start, end, direction_type, rule_name, is_doubtful)


def _whole_line(script_line: ScriptLine, element_type: ScriptElementType, rule_name: str) -> ClassifiedSegment:
    """One segment covering the whole line."""
    return ClassifiedSegment(0, len(script_line.text), element_type, rule_name)


def _front_matter_or_note(script_line: ScriptLine) -> ScriptElementType:
    """Above the body, writer's notes stay notes; everything else is front matter."""
    return ScriptElementType.NOTE if is_writer_note(script_line) else ScriptElementType.FRONT_MATTER
