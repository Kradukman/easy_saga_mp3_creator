"""Overviews of an analyzed script: chapters, lists of elements per type, character statistics.

Everything is computed from `AnalyzedScript.classified_lines`; the UI shows these
lists and uses `line_index` to jump back to the line in the full script.
"""

from bisect import bisect_right
from dataclasses import dataclass

from easy_saga.core.script_analysis.classified_script import AnalyzedScript
from easy_saga.core.script_analysis.script_element_type import ScriptElementType

# Front matter is listed with the writer's notes (same color, same "Notes" view).
_ELEMENT_TYPES_SHOWN_AS_NOTES = {ScriptElementType.NOTE, ScriptElementType.FRONT_MATTER}


@dataclass(frozen=True)
class ScriptChapter:
    """A chapter heading and the lines it covers.

    Attributes:
        title: Heading text, e.g. "SEQUENCE 01".
        line_index: Index of the heading line.
        end_line_index: Index just after the last line of the chapter.
    """

    title: str
    line_index: int
    end_line_index: int


@dataclass(frozen=True)
class ScriptOccurrence:
    """One classified segment, with its context, for list views.

    Attributes:
        line_index: Line of the segment in the script.
        chapter_title: Title of the chapter containing it ("" before the first chapter).
        speaker_name: Character speaking on that line, if any.
        element_type: Type of the segment.
        text: Text of the segment.
        is_doubtful: The classifier was not sure about the type.
    """

    line_index: int
    chapter_title: str
    speaker_name: str
    element_type: ScriptElementType
    text: str
    is_doubtful: bool


@dataclass(frozen=True)
class CharacterStats:
    """How much a character speaks.

    Attributes:
        name: Display name of the character.
        spoken_line_count: Number of times the character speaks (number of cues).
        word_count: Number of words in the character's dialog.
        first_chapter_title: Chapter of the first cue ("" before the first chapter).
    """

    name: str
    spoken_line_count: int
    word_count: int
    first_chapter_title: str


def list_chapters(analyzed_script: AnalyzedScript) -> list[ScriptChapter]:
    """Return the chapters in reading order; each one ends where the next one starts."""
    heading_line_indexes = [
        classified_line.line_index
        for classified_line in analyzed_script.classified_lines
        if any(segment.element_type == ScriptElementType.CHAPTER for segment in classified_line.segments)
    ]
    line_count = len(analyzed_script.classified_lines)
    end_line_indexes = heading_line_indexes[1:] + [line_count]
    script_lines = analyzed_script.loaded_script.lines
    return [
        ScriptChapter(script_lines[line_index].text.strip(), line_index, end_line_index)
        for line_index, end_line_index in zip(heading_line_indexes, end_line_indexes)
    ]


def find_chapter_at(chapters: list[ScriptChapter], line_index: int) -> ScriptChapter | None:
    """Return the chapter containing `line_index`, or None before the first chapter."""
    chapter_start_indexes = [chapter.line_index for chapter in chapters]
    chapter_position = bisect_right(chapter_start_indexes, line_index) - 1
    return chapters[chapter_position] if chapter_position >= 0 else None


def list_occurrences(
    analyzed_script: AnalyzedScript,
    element_types: set[ScriptElementType] | None = None,
    speaker_name: str = "",
    only_doubtful: bool = False,
) -> list[ScriptOccurrence]:
    """Return the segments matching the filters, in reading order.

    Args:
        element_types: Keep only these types (None keeps all). NOTE also brings front matter.
        speaker_name: Keep only lines spoken by this character, alone or with others ("" keeps all).
        only_doubtful: Keep only segments the classifier was not sure about.
    """
    if element_types is not None and ScriptElementType.NOTE in element_types:
        element_types = element_types | _ELEMENT_TYPES_SHOWN_AS_NOTES
    chapters = list_chapters(analyzed_script)
    script_lines = analyzed_script.loaded_script.lines
    occurrences = []
    for classified_line in analyzed_script.classified_lines:
        if speaker_name and speaker_name not in classified_line.speaker_names:
            continue
        for segment in classified_line.segments:
            if element_types is not None and segment.element_type not in element_types:
                continue
            if only_doubtful and not segment.is_doubtful:
                continue
            occurrences.append(
                ScriptOccurrence(
                    line_index=classified_line.line_index,
                    chapter_title=_get_chapter_title(chapters, classified_line.line_index, segment.element_type),
                    speaker_name=", ".join(classified_line.speaker_names),
                    element_type=segment.element_type,
                    text=script_lines[classified_line.line_index].text[segment.start : segment.end].strip(),
                    is_doubtful=segment.is_doubtful,
                )
            )
    return occurrences


def compute_character_stats(analyzed_script: AnalyzedScript) -> list[CharacterStats]:
    """Return, for each character, the number of cues and of dialog words, in name order.

    A line shared by several characters ("Joe + Lala", a "Tous" line) counts for each of them.
    """
    chapters = list_chapters(analyzed_script)
    spoken_line_counts: dict[str, int] = {}
    word_counts: dict[str, int] = {}
    first_chapter_titles: dict[str, str] = {}
    script_lines = analyzed_script.loaded_script.lines
    for classified_line in analyzed_script.classified_lines:
        line_text = script_lines[classified_line.line_index].text
        for segment in classified_line.segments:
            if segment.element_type == ScriptElementType.CHARACTER:
                chapter_title = _get_chapter_title(chapters, classified_line.line_index, segment.element_type)
                for speaker_name in classified_line.speaker_names:
                    spoken_line_counts[speaker_name] = spoken_line_counts.get(speaker_name, 0) + 1
                    first_chapter_titles.setdefault(speaker_name, chapter_title)
            elif segment.element_type == ScriptElementType.DIALOG:
                segment_word_count = len(line_text[segment.start : segment.end].split())
                for speaker_name in classified_line.speaker_names:
                    word_counts[speaker_name] = word_counts.get(speaker_name, 0) + segment_word_count
    return [
        CharacterStats(name, spoken_line_counts.get(name, 0), word_counts.get(name, 0), first_chapter_titles.get(name, ""))
        for name in analyzed_script.character_names
    ]


def _get_chapter_title(chapters: list[ScriptChapter], line_index: int, element_type: ScriptElementType) -> str:
    """Title of the chapter containing the line; "" for a heading itself (it is the chapter)."""
    if element_type == ScriptElementType.CHAPTER:
        return ""
    chapter = find_chapter_at(chapters, line_index)
    return chapter.title if chapter else ""
