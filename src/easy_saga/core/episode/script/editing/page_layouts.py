"""Page layouts of the script editor (US podcast, BBC radio, the user's own…), defined as plain data.

A layout only changes how the script looks: the elements and the saved file stay the
same. To add a built-in layout, add one `ScriptPageLayout` to `SCRIPT_PAGE_LAYOUTS`.
The user's own layouts are saved in the project (`page_layout_to_json`).
The "original formatting" layout shows each line as the source file had it
(bold, italic, font of each part, centered and indented lines) instead of a layout.
"""

from dataclasses import dataclass, field, fields, replace

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.line_types import get_line_type, is_direction_type, list_editable_types
from easy_saga.core.episode.script.text_format import TextFormat, text_format_from_json, text_format_to_json

ORIGINAL_FORMATTING_KEY = "original"
CUSTOM_LAYOUT_KEY_PREFIX = "custom_"
# Types that have a format in a layout, in the order the layout editor shows them.
LAID_OUT_TYPES = list_editable_types()


@dataclass(frozen=True)
class ElementPageFormat:
    """How one kind of line looks on the page (indents in inches, space in lines)."""

    left_indent: float = 0.0
    right_indent: float = 0.0
    space_above: float = 0.0
    is_all_caps: bool = False
    is_bold: bool = False
    is_italic: bool = False
    is_underlined: bool = False
    is_dimmed: bool = False  # notes: grey text


_ELEMENT_FORMAT_FIELD_NAMES = tuple(format_field.name for format_field in fields(ElementPageFormat))
_ELEMENT_TYPE_VALUES = {element_type.value for element_type in ScriptElementType}


@dataclass(frozen=True)
class ScriptPageLayout:
    """A page layout: the text width, one format per kind of line, and the gutter tags.

    Attributes:
        key: Saved in the episode ("us_podcast", "custom_1"…).
        text_width: Width of the text column, in inches.
        formats: Format of each element type, for lines between speeches.
        speech_direction_format: Indents (and slant) of a direction inside a speech.
        tags: Short label of each type, shown in the gutter ("SFX", "F/X"…).
        name: Name chosen by the user for a custom layout ("" for built-in ones, named in the UI).
        uses_source_formatting: Lines are shown with the formatting of the source file.
        text_formats: Character formatting of each line type on top of its format (font, colors…),
            as the user chose it in the editor.
        character_formats: Format of a character's name in cue lines, by normalized name.
        setup_formats: Format of the cues said with a recording setup, by setup id.
    """

    key: str
    text_width: float
    formats: dict[ScriptElementType, ElementPageFormat]
    speech_direction_format: ElementPageFormat
    tags: dict[ScriptElementType, str]
    name: str = ""
    uses_source_formatting: bool = False
    text_formats: dict[ScriptElementType, TextFormat] = field(default_factory=dict)
    character_formats: dict[str, TextFormat] = field(default_factory=dict)
    setup_formats: dict[str, TextFormat] = field(default_factory=dict)


_DEFAULT_TAGS = {element_type: get_line_type(element_type).default_tag for element_type in LAID_OUT_TYPES}

US_PODCAST_LAYOUT = ScriptPageLayout(
    key="us_podcast",
    text_width=6.5,  # Letter page with 1" margins
    formats={
        ScriptElementType.SCENE: ElementPageFormat(space_above=2, is_all_caps=True, is_bold=True),
        ScriptElementType.CHARACTER: ElementPageFormat(left_indent=2.0, space_above=1, is_all_caps=True),
        ScriptElementType.DIALOG: ElementPageFormat(left_indent=1.0, right_indent=1.5),
        ScriptElementType.INDICATION: ElementPageFormat(space_above=1),
        ScriptElementType.SOUND_DESIGN: ElementPageFormat(
            space_above=1, is_all_caps=True, is_bold=True, is_underlined=True
        ),
        ScriptElementType.MUSIC: ElementPageFormat(space_above=1, is_all_caps=True, is_bold=True, is_underlined=True),
        ScriptElementType.PLACE: ElementPageFormat(space_above=1, is_all_caps=True, is_bold=True, is_underlined=True),
        ScriptElementType.NOTE: ElementPageFormat(space_above=1, is_italic=True, is_dimmed=True),
    },
    speech_direction_format=ElementPageFormat(left_indent=1.5, right_indent=2.0, is_italic=True),
    tags=dict(_DEFAULT_TAGS),
)

# Close to the BBC Writersroom radio drama format; the real one puts the name and the
# speech on the same line and numbers the speeches (needs the future layout system).
BBC_RADIO_LAYOUT = ScriptPageLayout(
    key="bbc_radio",
    text_width=6.3,  # A4 page
    formats={
        ScriptElementType.SCENE: ElementPageFormat(space_above=2, is_all_caps=True, is_bold=True, is_underlined=True),
        ScriptElementType.CHARACTER: ElementPageFormat(space_above=1, is_all_caps=True),
        ScriptElementType.DIALOG: ElementPageFormat(left_indent=1.5, right_indent=0.5),
        ScriptElementType.INDICATION: ElementPageFormat(left_indent=1.5, space_above=1, is_italic=True),
        ScriptElementType.SOUND_DESIGN: ElementPageFormat(
            left_indent=1.5, space_above=1, is_all_caps=True, is_underlined=True
        ),
        ScriptElementType.MUSIC: ElementPageFormat(
            left_indent=1.5, space_above=1, is_all_caps=True, is_underlined=True
        ),
        ScriptElementType.PLACE: ElementPageFormat(
            left_indent=1.5, space_above=1, is_all_caps=True, is_underlined=True
        ),
        ScriptElementType.NOTE: ElementPageFormat(space_above=1, is_italic=True, is_dimmed=True),
    },
    speech_direction_format=ElementPageFormat(left_indent=1.5, right_indent=0.5, is_italic=True),
    tags={
        **_DEFAULT_TAGS,
        ScriptElementType.SOUND_DESIGN: "F/X",
        ScriptElementType.MUSIC: "GRAMS",
        ScriptElementType.PLACE: "ATMOS",
    },
)

# The lines as written in the source file: no indent or style from a layout, one blank line
# between paragraphs (as most word processor scripts have), notes still dimmed.
ORIGINAL_FORMATTING_LAYOUT = ScriptPageLayout(
    key=ORIGINAL_FORMATTING_KEY,
    text_width=6.5,
    formats={
        **{element_type: ElementPageFormat(space_above=1) for element_type in LAID_OUT_TYPES},
        ScriptElementType.DIALOG: ElementPageFormat(),
        ScriptElementType.NOTE: ElementPageFormat(space_above=1, is_dimmed=True),
    },
    speech_direction_format=ElementPageFormat(),
    tags=dict(_DEFAULT_TAGS),
    uses_source_formatting=True,
)

SCRIPT_PAGE_LAYOUTS = {layout.key: layout for layout in (US_PODCAST_LAYOUT, BBC_RADIO_LAYOUT)}
DEFAULT_LAYOUT_KEY = US_PODCAST_LAYOUT.key


def get_element_page_format(
    layout: ScriptPageLayout, element_type: ScriptElementType, is_in_speech: bool
) -> ElementPageFormat:
    """Format of a line; a direction inside a speech takes the speech indents (and keeps its style)."""
    element_format = layout.formats.get(element_type, ElementPageFormat())
    if not (is_in_speech and is_direction_type(element_type)):
        return element_format
    speech_format = layout.speech_direction_format
    return replace(
        element_format,
        left_indent=speech_format.left_indent,
        right_indent=speech_format.right_indent,
        space_above=0,
        is_italic=element_format.is_italic or speech_format.is_italic,
    )


def with_type_formats(layout: ScriptPageLayout, type_formats: dict[ScriptElementType, TextFormat]) -> ScriptPageLayout:
    """The layout with these changes to the style of some line types (an episode's modified layout)."""
    if not type_formats:
        return layout
    text_formats = dict(layout.text_formats)
    for element_type, type_format in type_formats.items():
        text_formats[element_type] = text_formats.get(element_type, TextFormat()).merged_with(type_format)
    return replace(layout, text_formats=text_formats)


def find_page_layout(layout_key: str, custom_layouts: tuple[ScriptPageLayout, ...]) -> ScriptPageLayout:
    """The built-in, original or custom layout with this key (the default layout if unknown)."""
    if layout_key == ORIGINAL_FORMATTING_KEY:
        return ORIGINAL_FORMATTING_LAYOUT
    custom_layouts_by_key = {custom_layout.key: custom_layout for custom_layout in custom_layouts}
    return SCRIPT_PAGE_LAYOUTS.get(layout_key) or custom_layouts_by_key.get(layout_key) or US_PODCAST_LAYOUT


def build_custom_layout(
    base_layout: ScriptPageLayout, existing_layouts: tuple[ScriptPageLayout, ...], name: str
) -> ScriptPageLayout:
    """A new custom layout starting as a copy of `base_layout`, with a key not used yet."""
    used_keys = {existing_layout.key for existing_layout in existing_layouts}
    layout_number = 1
    while f"{CUSTOM_LAYOUT_KEY_PREFIX}{layout_number}" in used_keys:
        layout_number += 1
    return replace(
        base_layout,
        key=f"{CUSTOM_LAYOUT_KEY_PREFIX}{layout_number}",
        name=name,
        formats=dict(base_layout.formats),
        tags=dict(base_layout.tags),
        uses_source_formatting=False,
        text_formats=dict(base_layout.text_formats),
        character_formats=dict(base_layout.character_formats),
        setup_formats=dict(base_layout.setup_formats),
    )


def page_layout_to_json(page_layout: ScriptPageLayout) -> dict:
    """Convert a layout to a JSON-ready dictionary (formats keyed by element type value)."""
    return {
        "key": page_layout.key,
        "name": page_layout.name,
        "text_width": page_layout.text_width,
        "formats": {
            element_type.value: _element_format_to_json(element_format)
            for element_type, element_format in page_layout.formats.items()
        },
        "speech_direction_format": _element_format_to_json(page_layout.speech_direction_format),
        "tags": {element_type.value: tag for element_type, tag in page_layout.tags.items()},
        "text_formats": {
            element_type.value: text_format_to_json(text_format)
            for element_type, text_format in page_layout.text_formats.items()
        },
        "character_formats": {
            character_key: text_format_to_json(text_format)
            for character_key, text_format in page_layout.character_formats.items()
        },
        "setup_formats": {
            setup_id: text_format_to_json(text_format) for setup_id, text_format in page_layout.setup_formats.items()
        },
    }


def page_layout_from_json(json_layout: object) -> ScriptPageLayout | None:
    """Rebuild a saved custom layout; None when it is malformed (unknown types are skipped)."""
    if not isinstance(json_layout, dict):
        return None
    try:
        return ScriptPageLayout(
            key=str(json_layout["key"]),
            name=str(json_layout.get("name", "")),
            text_width=float(json_layout["text_width"]),
            formats={
                ScriptElementType(type_value): _element_format_from_json(json_format)
                for type_value, json_format in json_layout.get("formats", {}).items()
                if type_value in _ELEMENT_TYPE_VALUES
            },
            speech_direction_format=_element_format_from_json(json_layout.get("speech_direction_format", {})),
            tags={
                ScriptElementType(type_value): str(tag)
                for type_value, tag in json_layout.get("tags", {}).items()
                if type_value in _ELEMENT_TYPE_VALUES
            },
            text_formats={
                ScriptElementType(type_value): text_format_from_json(json_format)
                for type_value, json_format in json_layout.get("text_formats", {}).items()
                if type_value in _ELEMENT_TYPE_VALUES
            },
            character_formats={
                name_key(str(character_key)): text_format_from_json(json_format)
                for character_key, json_format in json_layout.get("character_formats", {}).items()
            },
            setup_formats={
                str(setup_id): text_format_from_json(json_format)
                for setup_id, json_format in json_layout.get("setup_formats", {}).items()
            },
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _element_format_to_json(element_format: ElementPageFormat) -> dict:
    """Only the values that differ from the default are written."""
    default_format = ElementPageFormat()
    return {
        field_name: getattr(element_format, field_name)
        for field_name in _ELEMENT_FORMAT_FIELD_NAMES
        if getattr(element_format, field_name) != getattr(default_format, field_name)
    }


def _element_format_from_json(json_format: dict) -> ElementPageFormat:
    """Known fields are read with the type of their default value; others are ignored."""
    default_format = ElementPageFormat()
    format_values = {}
    for field_name in _ELEMENT_FORMAT_FIELD_NAMES:
        if field_name in json_format:
            field_type = type(getattr(default_format, field_name))
            format_values[field_name] = field_type(json_format[field_name])
    return ElementPageFormat(**format_values)


# A short script with every line type, to see a layout while it is edited (the layout popup).
LAYOUT_SAMPLE_ELEMENTS = [
    ScriptElement(ScriptElementType.SCENE, "Scène 1 - Le hangar"),
    ScriptElement(ScriptElementType.SOUND_DESIGN, "Explosions en fond"),
    ScriptElement(ScriptElementType.MUSIC, "Thème de l'évasion"),
    ScriptElement(ScriptElementType.PLACE, "Ambiance hangar"),
    ScriptElement(ScriptElementType.CHARACTER, "Neli"),
    ScriptElement(ScriptElementType.INDICATION, "essoufflée", is_in_speech=True),
    ScriptElement(
        ScriptElementType.DIALOG,
        "Par ici ! (hurlant) Vite !",
        inline_segments=(InlineSegment(10, 19, ScriptElementType.INDICATION),),
    ),
    ScriptElement(ScriptElementType.CHARACTER, "Kergan"),
    ScriptElement(ScriptElementType.DIALOG, "Tout est bouché !"),
    ScriptElement(ScriptElementType.INDICATION, "Ils courent vers la navette"),
    ScriptElement(ScriptElementType.NOTE, "Ajouter une alarme ?"),
]
