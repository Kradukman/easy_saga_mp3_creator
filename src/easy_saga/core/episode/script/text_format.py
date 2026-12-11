"""The user's formatting of the script: letters, a character's name, a setup's cues, a whole line type.

Formats are layered when a line is drawn: the layout's style of the line type, then the episode's
own changes to that type, then the format of the line's setup (on its cue), then the format of the
character (their name in cue lines), then the line's own formatted parts (`FormatRun`).
A `TextFormat` only says what it changes: an unset attribute keeps what the layers below give.
"""

from dataclasses import dataclass, field, fields, replace

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_element_type import ScriptElementType


@dataclass(frozen=True)
class TextFormat:
    """Character formatting; None / "" / 0 means "not set" (the layers below show through).

    Attributes:
        font_family, font_size: Font and size in points.
        is_bold, is_italic, is_underlined, is_strikethrough: Set to True or False, or None (not set).
        text_color, background_color: "#rrggbb", or "".
    """

    font_family: str = ""
    font_size: float = 0.0
    is_bold: bool | None = None
    is_italic: bool | None = None
    is_underlined: bool | None = None
    is_strikethrough: bool | None = None
    text_color: str = ""
    background_color: str = ""

    @property
    def is_empty(self) -> bool:
        """True when the format changes nothing."""
        return self == TextFormat()

    def merged_with(self, other: "TextFormat") -> "TextFormat":
        """This format with what `other` sets on top (the other one wins where it says something)."""
        changes = {
            format_field.name: getattr(other, format_field.name)
            for format_field in fields(other)
            if _is_set(other, format_field.name)
        }
        return replace(self, **changes)


@dataclass(frozen=True)
class FormatRun:
    """The user's formatting of a part of a line: [start, end) of its text."""

    start: int
    end: int
    text_format: TextFormat


@dataclass(frozen=True)
class EpisodeFormatting:
    """The formatting rules of one episode (the letters' own formats are in the lines).

    Attributes:
        type_formats: Changes to the layout's style of a line type, in this episode only
            ("US podcast (modified)") until saved as a custom layout.
        character_formats: Format of a character's name in every cue line, by normalized name.
        setup_formats: Format of the cue of every line said with a recording setup, by setup id.
    """

    type_formats: dict[ScriptElementType, TextFormat] = field(default_factory=dict)
    character_formats: dict[str, TextFormat] = field(default_factory=dict)
    setup_formats: dict[str, TextFormat] = field(default_factory=dict)

    @property
    def is_layout_modified(self) -> bool:
        """True when a line type's layout was changed for the episode."""
        return bool(self.type_formats)

    def with_type_format(self, element_type: ScriptElementType, text_format: TextFormat) -> "EpisodeFormatting":
        """All lines of this type also get `text_format` (added to the type's earlier changes)."""
        merged_format = self.type_formats.get(element_type, TextFormat()).merged_with(text_format)
        return replace(self, type_formats={**self.type_formats, element_type: merged_format})

    def without_type_formats(self) -> "EpisodeFormatting":
        """Back to the layout as it is (after saving the changes as a custom layout, or to reset them)."""
        return replace(self, type_formats={})

    def with_character_format(self, character_key: str, text_format: TextFormat) -> "EpisodeFormatting":
        """The character's name is drawn with exactly `text_format` (it replaces the previous one)."""
        return replace(self, character_formats=_with_entry(self.character_formats, character_key, text_format))

    def with_setup_format(self, setup_id: str, text_format: TextFormat) -> "EpisodeFormatting":
        """The cues of the setup's lines are drawn with exactly `text_format` (it replaces the previous one)."""
        return replace(self, setup_formats=_with_entry(self.setup_formats, setup_id, text_format))


def clip_format_runs(format_runs: tuple[FormatRun, ...], start: int, end: int) -> tuple[FormatRun, ...]:
    """The parts of the runs inside [start, end), with offsets from `start` (a line cut into elements)."""
    clipped_runs = []
    for format_run in format_runs:
        clipped_start, clipped_end = max(format_run.start, start), min(format_run.end, end)
        if clipped_start < clipped_end:
            clipped_runs.append(FormatRun(clipped_start - start, clipped_end - start, format_run.text_format))
    return tuple(clipped_runs)


def text_format_to_json(text_format: TextFormat) -> dict:
    """Only the attributes that are set."""
    return {
        format_field.name: getattr(text_format, format_field.name)
        for format_field in fields(text_format)
        if _is_set(text_format, format_field.name)
    }


def text_format_from_json(json_format: object) -> TextFormat:
    """Unknown or malformed attributes are ignored."""
    if not isinstance(json_format, dict):
        return TextFormat()
    known_values = {}
    for format_field in fields(TextFormat):
        if format_field.name in json_format:
            known_values[format_field.name] = _read_value(format_field.name, json_format[format_field.name])
    return TextFormat(**known_values)


def format_runs_to_json(format_runs: tuple[FormatRun, ...]) -> list:
    """The runs as JSON values: [start, end, format] each."""
    return [
        [format_run.start, format_run.end, text_format_to_json(format_run.text_format)] for format_run in format_runs
    ]


def format_runs_from_json(json_runs: object) -> tuple[FormatRun, ...]:
    """The runs read back from JSON values; anything else gives none."""
    if not isinstance(json_runs, list):
        return ()
    return tuple(
        FormatRun(int(start), int(end), text_format_from_json(json_format)) for start, end, json_format in json_runs
    )


def episode_formatting_to_json(formatting: EpisodeFormatting) -> dict:
    """The episode's formats as JSON values: per line type, per character, per recording setup."""
    return {
        "type_formats": {
            element_type.value: text_format_to_json(text_format)
            for element_type, text_format in formatting.type_formats.items()
        },
        "character_formats": {
            character_key: text_format_to_json(text_format)
            for character_key, text_format in formatting.character_formats.items()
        },
        "setup_formats": {
            setup_id: text_format_to_json(text_format) for setup_id, text_format in formatting.setup_formats.items()
        },
    }


def episode_formatting_from_json(json_formatting: object) -> EpisodeFormatting:
    """The saved rules; a missing or malformed part is empty (unknown line types are skipped)."""
    if not isinstance(json_formatting, dict):
        return EpisodeFormatting()
    type_values = {element_type.value for element_type in ScriptElementType}
    return EpisodeFormatting(
        type_formats={
            ScriptElementType(type_value): text_format_from_json(json_format)
            for type_value, json_format in _read_dict(json_formatting, "type_formats").items()
            if type_value in type_values
        },
        character_formats={
            name_key(str(character_key)): text_format_from_json(json_format)
            for character_key, json_format in _read_dict(json_formatting, "character_formats").items()
        },
        setup_formats={
            str(setup_id): text_format_from_json(json_format)
            for setup_id, json_format in _read_dict(json_formatting, "setup_formats").items()
        },
    )


def _is_set(text_format: TextFormat, field_name: str) -> bool:
    """True when the format says something for this attribute (False for "not bold" is something)."""
    value = getattr(text_format, field_name)
    if field_name.startswith("is_"):
        return value is not None
    if field_name == "font_size":
        return value > 0
    return value != ""


def _read_value(field_name: str, json_value: object) -> object:
    if field_name == "font_size":
        return float(json_value)
    if field_name.startswith("is_"):
        return None if json_value is None else bool(json_value)
    return str(json_value)


def _read_dict(json_object: dict, key: str) -> dict:
    value = json_object.get(key, {})
    return value if isinstance(value, dict) else {}


def _with_entry(formats: dict[str, TextFormat], key: str, text_format: TextFormat) -> dict[str, TextFormat]:
    """The formats with this entry set, or removed when the format is empty."""
    changed_formats = {other_key: other_format for other_key, other_format in formats.items() if other_key != key}
    if not text_format.is_empty:
        changed_formats[key] = text_format
    return changed_formats
