"""Find the character cue (who speaks) in a script line, for each writing convention.

Conventions seen in real scripts:
- NAME_LINE_WITH_COLON:  "Tyfus :" alone on its line, dialog on the next lines.
- CENTERED_NAME_LINE:    a centered "Jerefa VO" line, dialog in the next paragraph.
- UPPERCASE_NAME_LINE:   "ERNEST" alone on its line, dialog in the next paragraph.
- INLINE:                "Guillaume: dialog", "Juge - dialog", "NELI -- dialog".
- NATIVE:                the file stores the element types itself (Final Draft .fdx).

A cue may carry qualifiers that are indications, not part of the name:
"Jerefa VO", "Zarbi (voix off)", "OUVRIER 1, megaphone", "Feuille (cachée)".
"""

import re
from dataclasses import dataclass
from enum import Enum

from easy_saga.core.episode.script.script_line import ScriptLine


class CharacterCueStyle(Enum):
    """How a writer marks the character who speaks."""

    NAME_LINE_WITH_COLON = "name_line_with_colon"
    CENTERED_NAME_LINE = "centered_name_line"
    UPPERCASE_NAME_LINE = "uppercase_name_line"
    INLINE = "inline"
    NATIVE = "native"
    NONE = "none"  # no convention found: no character detected


# Separators between the name and the dialog in INLINE style, most specific first.
# " - " also stands for " – " and " — " (see _EQUIVALENT_INLINE_SEPARATORS).
INLINE_SEPARATORS = (" -- ", " - ", ":")
# Hyphen, en dash and em dash look alike and Word's AutoCorrect turns " - " into " – "
# while typing: in one script they are the same separator.
_DASH_SEPARATORS = (" - ", " – ", " — ")
_EQUIVALENT_INLINE_SEPARATORS = {dash_separator: _DASH_SEPARATORS for dash_separator in _DASH_SEPARATORS}

# Limits of a plausible character name (after removing qualifiers).
_MAX_NAME_WORDS = 4
_MAX_NAME_LENGTH = 30
_MAX_NAME_LINE_LENGTH = 50
_NAME_LINE_WITH_COLON_PATTERN = re.compile(r"^\s*(?P<cue>[^:]+?)\s*:\s*$")
_PARENTHESIZED_PATTERN = re.compile(r"\([^)]*\)")
# Voice-over / off-screen markers written after the name: "VO", "V.O.", "off", "voix off".
_VOICE_OVER_SUFFIX_PATTERN = re.compile(r"\s+(v\.?\s?o\.?|off|voix off|hors champ)\s*$", re.IGNORECASE)
# The same markers written before the name: "VO Tyfus".
_VOICE_OVER_PREFIX_PATTERN = re.compile(r"^\s*(v\.?\s?o\.?)\s+", re.IGNORECASE)
# "Voix off" alone is the narrator's name: its "off" is not a qualifier of a character "Voix".
_NARRATOR_NAME_PATTERN = re.compile(r"^\s*voix\s*$", re.IGNORECASE)
_SENTENCE_END_CHARACTERS = (".", "!", "?", "…", ";")


@dataclass(frozen=True)
class CharacterCue:
    """Where the name, its qualifiers and the dialog are in a cue line.

    Attributes:
        name: Character name without qualifiers, as written ("Mike powel").
        name_span: (start, end) of the name in the line text.
        qualifier_spans: (start, end) of each qualifier ("VO", "(voix off)", "megaphone").
        dialog_start: Index where inline dialog starts, or None for a name-only line.
    """

    name: str
    name_span: tuple[int, int]
    qualifier_spans: tuple[tuple[int, int], ...]
    dialog_start: int | None


def parse_character_cue(
    lines: tuple[ScriptLine, ...],
    line_index: int,
    cue_style: CharacterCueStyle,
    inline_separator: str = "",
) -> CharacterCue | None:
    """Return the character cue of `lines[line_index]` for this convention, or None.

    Name-line styles need the dialog right below (at most one blank line between,
    as in RTF scripts), so a lone title at the end of a section is not a cue.
    """
    script_line = lines[line_index]
    if script_line.is_blank:
        return None
    if cue_style == CharacterCueStyle.INLINE:
        # "NELI --" with the dialog on the next line is accepted when text follows.
        return _parse_inline_cue(script_line.text, inline_separator, _is_followed_by_text(lines, line_index))
    if not _is_followed_by_text(lines, line_index):
        return None
    if cue_style == CharacterCueStyle.NAME_LINE_WITH_COLON:
        colon_match = _NAME_LINE_WITH_COLON_PATTERN.match(script_line.text)
        if colon_match is None:
            return None
        return _build_cue(script_line.text, colon_match.start("cue"), colon_match.end("cue"), None)
    if cue_style == CharacterCueStyle.CENTERED_NAME_LINE and script_line.is_centered:
        return _parse_name_only_line(script_line.text)
    if cue_style == CharacterCueStyle.UPPERCASE_NAME_LINE and script_line.is_all_caps:
        return _parse_name_only_line(script_line.text)
    return None


def _is_followed_by_text(lines: tuple[ScriptLine, ...], line_index: int) -> bool:
    """True if one of the next two lines has text (dialog may follow a single blank line)."""
    following_lines = lines[line_index + 1 : line_index + 3]
    return any(not following_line.is_blank for following_line in following_lines)


def _parse_name_only_line(line_text: str) -> CharacterCue | None:
    """Parse a line holding only a name (and qualifiers); sentences are rejected."""
    stripped_text = line_text.strip()
    if len(stripped_text) > _MAX_NAME_LINE_LENGTH or stripped_text.endswith(_SENTENCE_END_CHARACTERS):
        return None
    cue_start = line_text.index(stripped_text)
    return _build_cue(line_text, cue_start, cue_start + len(stripped_text), None)


def _parse_inline_cue(line_text: str, inline_separator: str, is_name_only_allowed: bool) -> CharacterCue | None:
    """Parse "Name<separator>dialog": the text before the first separator must be a name.

    With `is_name_only_allowed`, "Name<separator>" without dialog is a name-only cue
    (dialog_start None): its dialog is on the next lines.
    """
    separator_index, separator_length = _find_first_separator(line_text, inline_separator)
    if separator_index <= 0:
        return None
    dialog_start = separator_index + separator_length
    if not line_text[dialog_start:].strip():
        if not is_name_only_allowed:
            return None
        dialog_start = None
    cue_text = line_text[:separator_index]
    cue_start = len(cue_text) - len(cue_text.lstrip())
    cue_end = len(cue_text.rstrip())
    if cue_end <= cue_start:
        return None
    return _build_cue(line_text, cue_start, cue_end, dialog_start)


def _find_first_separator(line_text: str, inline_separator: str) -> tuple[int, int]:
    """Return (index, length) of the first separator equivalent to `inline_separator`; index -1 if none."""
    # A trailing space lets " -- " match at the very end of "NELI --". A separator inside parentheses
    # belongs to a qualifier: "Luc (EQ : porte) : Mike ?" is cut at the second colon.
    searchable_text = _PARENTHESIZED_PATTERN.sub(_blank_out, line_text) + " "
    found_separators = [
        (searchable_text.find(separator), len(separator))
        for separator in _EQUIVALENT_INLINE_SEPARATORS.get(inline_separator, (inline_separator,))
        if separator in searchable_text
    ]
    return min(found_separators, default=(-1, 0))


def _blank_out(parenthesized_match: re.Match) -> str:
    """The same number of characters, none of them a separator (positions in the line are kept)."""
    return "_" * len(parenthesized_match.group(0))


def _build_cue(line_text: str, cue_start: int, cue_end: int, dialog_start: int | None) -> CharacterCue | None:
    """Split the cue text into name and qualifiers; None if the name is not plausible."""
    voice_over_prefix_match = _VOICE_OVER_PREFIX_PATTERN.match(line_text, cue_start, cue_end)
    qualifier_spans = []
    if voice_over_prefix_match:
        qualifier_spans.append(voice_over_prefix_match.span(1))
        cue_start = voice_over_prefix_match.end()
    qualifier_spans += _find_qualifier_spans(line_text, cue_start, cue_end)
    name_end = min(
        [cue_end] + [qualifier_start for qualifier_start, _ in qualifier_spans if qualifier_start >= cue_start]
    )
    # The comma before a qualifier ("MERE, essoufflee") is not part of the name.
    name = line_text[cue_start:name_end].strip().rstrip(",").rstrip()
    if not _is_plausible_name(name):
        return None
    name_start = line_text.index(name, cue_start)
    return CharacterCue(
        name=name,
        name_span=(name_start, name_start + len(name)),
        qualifier_spans=tuple(sorted(qualifier_spans)),
        dialog_start=dialog_start,
    )


def _find_qualifier_spans(line_text: str, cue_start: int, cue_end: int) -> list[tuple[int, int]]:
    """Find "(…)", ", …" and a trailing "VO"/"off" inside the cue text."""
    cue_text = line_text[cue_start:cue_end]
    qualifier_spans = [
        (cue_start + match.start(), cue_start + match.end()) for match in _PARENTHESIZED_PATTERN.finditer(cue_text)
    ]
    text_before_parentheses = cue_text.split("(")[0]
    comma_index = text_before_parentheses.find(",")
    if comma_index >= 0:
        qualifier_spans.append((cue_start + comma_index + 1, cue_start + len(text_before_parentheses.rstrip())))
        text_before_parentheses = text_before_parentheses[:comma_index]
    voice_over_match = _VOICE_OVER_SUFFIX_PATTERN.search(text_before_parentheses.rstrip())
    is_narrator_name = voice_over_match and _NARRATOR_NAME_PATTERN.match(
        text_before_parentheses[: voice_over_match.start()]
    )
    if voice_over_match and not is_narrator_name:
        qualifier_spans.append((cue_start + voice_over_match.start(1), cue_start + voice_over_match.end(1)))
    return sorted(qualifier_spans)


def _is_plausible_name(name: str) -> bool:
    """A name has 1 to 4 words, starts with a capital letter and has no sentence punctuation."""
    if not name or len(name) > _MAX_NAME_LENGTH or len(name.split()) > _MAX_NAME_WORDS:
        return False
    if not name[0].isalpha() or not name[0].isupper():
        return False
    return not any(character in name for character in '.!?;:[]()"«»/')
