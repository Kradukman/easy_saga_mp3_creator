"""Questions about the lines of an analyzed script: is it a cue, who speaks, which editor element holds it.

`ScriptLineLookup` is a snapshot of the script as shown (the analysis, its structure, whether the text was edited);
build a new one when they change. Line indexes are those of the analysis; element indexes those of the editor
(the same once the text is edited: the analysis then comes from the editor, one line per element).
"""

from dataclasses import dataclass
from functools import cached_property

from easy_saga.core.episode.script.character_highlight import HighlightRange, move_ranges_to_elements
from easy_saga.core.episode.script.classified_script import AnalyzedScript, ClassifiedLine
from easy_saga.core.episode.script.editing.script_elements import list_element_source_positions
from easy_saga.core.episode.script.line_types import get_line_type
from easy_saga.core.episode.script.script_structure import ScriptStructure, Speech, find_speech_at_line


@dataclass(frozen=True)
class ScriptLineLookup:
    """Questions about the script's lines (their types, speakers, places), for the editor's line or element."""

    analyzed_script: AnalyzedScript | None
    structure: ScriptStructure
    is_text_edited: bool

    def get_line(self, line_index: int) -> ClassifiedLine | None:
        """The classified line, or None (no analysis, or an index outside the script)."""
        classified_lines = self.analyzed_script.classified_lines if self.analyzed_script else ()
        return classified_lines[line_index] if 0 <= line_index < len(classified_lines) else None

    def is_cue_line(self, line_index: int) -> bool:
        """True when the line names a character (a cue)."""
        classified_line = self.get_line(line_index)
        return classified_line is not None and classified_line.cue_segment is not None

    def list_speakers(self, line_indexes: list[int]) -> list[str]:
        """The characters speaking these lines, each once, in order."""
        speaker_names = [
            speaker_name
            for line_index in line_indexes
            if (classified_line := self.get_line(line_index)) is not None
            for speaker_name in classified_line.speaker_names
        ]
        return list(dict.fromkeys(speaker_names))

    def list_speakers_of_element(self, element_index: int) -> list[str]:
        """The speakers of the editor's element."""
        return self.list_speakers([self.element_to_line(element_index)])

    def get_first_speaker(self, line_index: int) -> str:
        """The line's first speaker, or "" when nobody speaks there."""
        speaker_names = self.list_speakers([line_index])
        return speaker_names[0] if speaker_names else ""

    def find_cue_line_of(self, line_index: int) -> int | None:
        """The cue line starting the speech this line belongs to (itself for a cue line), None outside speeches."""
        if self.is_cue_line(line_index):
            return line_index
        speech = find_speech_at_line(self.structure, line_index)
        return speech.first_line_index if speech is not None and self.is_cue_line(speech.first_line_index) else None

    def find_speech_at(self, line_index: int) -> Speech | None:
        """The speech of a character line, a dialog or an indication; None elsewhere (a scene, a sound, music…)."""
        classified_line = self.get_line(line_index)
        if classified_line is None:
            return None
        line_types = [get_line_type(segment.element_type) for segment in classified_line.segments]
        if not any(line_type.is_spoken or line_type.is_indication for line_type in line_types):
            return None
        return find_speech_at_line(self.structure, line_index)

    def element_to_line(self, element_index: int) -> int:
        """The analysis line of an editor element (-1 for none)."""
        if element_index < 0 or self.analyzed_script is None or self.is_text_edited:
            return element_index
        element_positions = self._element_positions
        return element_positions[element_index][0] if element_index < len(element_positions) else -1

    def line_to_element(self, line_index: int) -> int:
        """The editor element of an analysis line (the first one from it; the last element after the end)."""
        if self.is_text_edited:
            return line_index
        element_positions = self._element_positions
        return next(
            (element_index for element_index, position in enumerate(element_positions) if position[0] >= line_index),
            max(len(element_positions) - 1, 0),
        )

    def element_to_line_position(self, element_index: int, position_in_element: int) -> tuple[int, int] | None:
        """(analysis line, position in it) of a position in an editor element; None outside the script."""
        if self.is_text_edited:
            return element_index, position_in_element
        if not 0 <= element_index < len(self._element_positions):
            return None
        line_index, element_start = self._element_positions[element_index]
        return line_index, element_start + position_in_element

    def move_ranges_to_elements(self, line_ranges: list[HighlightRange]) -> list[HighlightRange]:
        """Ranges of analysis lines as ranges of editor elements (the same once the text is edited)."""
        return (
            list(line_ranges) if self.is_text_edited else move_ranges_to_elements(line_ranges, self._element_positions)
        )

    def find_cue_element_indexes(self, cue_line_indexes: list[int]) -> list[int]:
        """The editor element holding the cue of each line (one per line once the text is edited)."""
        if self.is_text_edited:
            return list(cue_line_indexes)
        cue_ranges = [
            HighlightRange(line_index, cue_segment.start, cue_segment.end, "")
            for line_index in cue_line_indexes
            if (classified_line := self.get_line(line_index)) is not None
            and (cue_segment := classified_line.cue_segment) is not None
        ]
        return [
            element_range.line_index for element_range in move_ranges_to_elements(cue_ranges, self._element_positions)
        ]

    @cached_property
    def _element_positions(self) -> list:
        return list_element_source_positions(self.analyzed_script)
