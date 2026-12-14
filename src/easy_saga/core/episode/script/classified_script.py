"""Results of the script classification: typed segments of each line."""

from dataclasses import dataclass, field

from easy_saga.core.episode.script.analysis.script_format_profile import ScriptFormatProfile
from easy_saga.core.episode.script.line_types import is_cue_type, is_dialog_type, is_scene_heading_type
from easy_saga.core.episode.script.loaded_script import LoadedScript
from easy_saga.core.episode.script.script_element_type import ScriptElementType


@dataclass(frozen=True)
class ClassifiedSegment:
    """A part of a line with one type, e.g. "(whispering)" inside a dialog line.

    Attributes:
        start: Index of the first character of the segment in the line text.
        end: Index just after the last character (Python slice convention).
        element_type: What the segment is.
        rule_name: Short name of the rule that decided the type (shown to explain it).
        is_doubtful: The rule was not sure: the UI highlights it for review.
    """

    start: int
    end: int
    element_type: ScriptElementType
    rule_name: str
    is_doubtful: bool = False


@dataclass(frozen=True)
class ClassifiedLine:
    """Typed segments of one script line, in reading order.

    Attributes:
        line_index: Index of the line in `LoadedScript.lines`.
        segments: Typed parts of the line (empty for a blank line).
        speaker_name: Character speaking on this line as written in the script ("Joe + Lala"), else "".
        speaker_names: The characters really speaking, after the user's decisions (typo merges,
            shared lines split, group lines): ("Joe", "Lala"). Empty when nobody speaks.
    """

    line_index: int
    segments: tuple[ClassifiedSegment, ...]
    speaker_name: str = ""
    speaker_names: tuple[str, ...] = ()

    @property
    def cue_segment(self) -> ClassifiedSegment | None:
        """The character cue of the line (who speaks), None when the line has none."""
        return next((segment for segment in self.segments if is_cue_type(segment.element_type)), None)

    @property
    def is_cue_line(self) -> bool:
        """True when the line names a character (a cue)."""
        return self.cue_segment is not None

    @property
    def is_scene_heading_line(self) -> bool:
        """True when the line holds a scene heading."""
        return any(is_scene_heading_type(segment.element_type) for segment in self.segments)

    @property
    def dialog_segments(self) -> tuple[ClassifiedSegment, ...]:
        """The parts of the line said by the character."""
        return tuple(segment for segment in self.segments if is_dialog_type(segment.element_type))


@dataclass(frozen=True)
class AnalyzedScript:
    """A script file read and classified, ready to display.

    Attributes:
        loaded_script: The lines as read from the file.
        format_profile: The writer's conventions detected in the script.
        classified_lines: One entry per line of `loaded_script.lines`, same order.
        character_names: Names of the speaking characters, sorted alphabetically.
    """

    loaded_script: LoadedScript
    format_profile: ScriptFormatProfile
    classified_lines: tuple[ClassifiedLine, ...]
    character_names: tuple[str, ...] = field(default_factory=tuple)
