"""The line types of a script and what each one is and does: the one place for logic that depends on the type.

A script is made of lines of a few types (scene, character, dialog, indication, sound design, music, note…).
Everything that depends on the type is a field of its `LineTypeSpec`: is it a direction, is it spoken, what
comes after Return, how Fountain writes it… Other modules ask the catalog (`get_line_type(element_type)`,
`list_line_types(...)`) instead of testing `element_type == ScriptElementType.X`. A new behavior that depends
on the type is a new field here. How a type looks in the app (name, color) is in
`ui/common/line_type_presentation.py`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from easy_saga.core.common.languages import ENGLISH, FRENCH
from easy_saga.core.episode.script.script_element_type import ScriptElementType


class LineSounds(Enum):
    """The sounds a line of the script has."""

    TAKES = "takes"  # the clips of the rushes that say it
    LIBRARY = "library"  # sounds of the sound library proposed for it


@dataclass(frozen=True)
class LineTypeSpec:
    """What a line type is and how it behaves.

    Attributes:
        element_type: The type.
        is_scene_heading: Starts a scene.
        is_cue: The character line: says who speaks next.
        is_dialog: Words said by the character.
        is_note: A writer's note, not part of the play.
        is_direction: Indication, sound design, music or place: inside a speech or between speeches.
        is_indication: An acting or stage direction (it can target a speaker).
        is_sound_design: A sound effect or an ambience the sound library can be asked for.
        is_place: A place and its ambience ("Ambiance taverne"); typed by the user, or found in a sound-design line
            that names a place.
        sounds: The sounds its lines have (None: none).
        spans_lines: A cue (sound, music) that can last until a later line.
        separates_turns: Between two speeches, it makes the second one not a direct reply.
        holds_inline_directions: Its text can hold typed words of other types ("(whispering)" in a dialog).
        editable_order: Position in the lists the user picks a type from (menus, layouts, list tabs);
            None for types the user never chooses (front matter, other).
        selection_cycle_order: Position when Tab cycles the type of selected whole lines.
        type_after_return: Type of the line Return creates after this one (None: a direction goes back to its origin).
        editor_type: The type the editor shows for it (an imported front matter is a note).
        default_tag: Short label in the editor's margin, when the layout gives none.
        starts_fountain_paragraph: Fountain writes a blank line before it.
        fountain_prefix: What Fountain writes before its text ("." forces a heading, "@" a character, "SFX: " a sound).
            The other text exports (Final Draft between speeches, Word, plain text) write the same words.
        fdx_paragraph_type: Final Draft's paragraph type ("Action": a paragraph whose type is read from its text).
        fdx_speech_paragraph_type: Final Draft's type inside a speech, when it differs ("Parenthetical"…).
        dictation_names: What the user says after "type" to dictate a line of this type (Livetyping), per language
            (`(language, names)` pairs, `get_dictation_names`), accents and case ignored; none for the types the user
            never chooses.
        is_dictated_alone: Its words can be dictated alone, line by line (Cmd+D): the long lines, typed slowly.
    """

    element_type: ScriptElementType
    is_scene_heading: bool = False
    is_cue: bool = False
    is_dialog: bool = False
    is_note: bool = False
    is_direction: bool = False
    is_indication: bool = False
    is_sound_design: bool = False
    is_place: bool = False
    sounds: LineSounds | None = None
    spans_lines: bool = False
    separates_turns: bool = False
    holds_inline_directions: bool = False
    editable_order: int | None = None
    selection_cycle_order: int | None = None
    type_after_return: ScriptElementType | None = None
    editor_type: ScriptElementType | None = None
    default_tag: str = ""
    starts_fountain_paragraph: bool = False
    fountain_prefix: str = ""
    fdx_paragraph_type: str = "Action"
    fdx_speech_paragraph_type: str = ""
    dictation_names: tuple[tuple[str, tuple[str, ...]], ...] = ()  # pairs, not a dict: the spec stays hashable
    is_dictated_alone: bool = False

    def get_dictation_names(self, language: str) -> tuple[str, ...]:
        """The names said in `language` to dictate this type; another language gets the English ones."""
        names_by_language = dict(self.dictation_names)
        return names_by_language.get(language, names_by_language.get(ENGLISH, ()))

    @property
    def is_spoken(self) -> bool:
        """The cue and the dialog are said by the character (a direction inside a speech is part of it too)."""
        return self.is_cue or self.is_dialog

    @property
    def shown_as(self) -> ScriptElementType:
        """The type the editor and the lists show (itself, or the type it is shown with)."""
        return self.editor_type or self.element_type


_LINE_TYPES = (
    LineTypeSpec(
        ScriptElementType.SCENE,
        is_scene_heading=True,
        separates_turns=True,
        editable_order=0,
        selection_cycle_order=6,
        type_after_return=ScriptElementType.INDICATION,
        default_tag="SC",
        starts_fountain_paragraph=True,
        fountain_prefix=".",
        fdx_paragraph_type="Scene Heading",
        dictation_names=((ENGLISH, ("scene", "sequence")), (FRENCH, ("scène", "séquence"))),
    ),
    LineTypeSpec(
        ScriptElementType.CHARACTER,
        is_cue=True,
        editable_order=1,
        selection_cycle_order=4,
        type_after_return=ScriptElementType.DIALOG,
        default_tag="CHAR",
        starts_fountain_paragraph=True,
        fountain_prefix="@",
        fdx_paragraph_type="Character",
        dictation_names=((ENGLISH, ("character",)), (FRENCH, ("personnage",))),
    ),
    LineTypeSpec(
        ScriptElementType.DIALOG,
        is_dialog=True,
        sounds=LineSounds.TAKES,
        holds_inline_directions=True,
        editable_order=2,
        selection_cycle_order=5,
        type_after_return=ScriptElementType.CHARACTER,
        default_tag="DIAL",
        fdx_paragraph_type="Dialogue",
        dictation_names=((ENGLISH, ("dialog",)), (FRENCH, ("dialogue",))),
        is_dictated_alone=True,
    ),
    LineTypeSpec(
        ScriptElementType.INDICATION,
        is_direction=True,
        is_indication=True,
        separates_turns=True,
        editable_order=3,
        selection_cycle_order=0,
        default_tag="IND",
        fdx_speech_paragraph_type="Parenthetical",
        dictation_names=((ENGLISH, ("indication", "direction")), (FRENCH, ("indication", "didascalie", "direction"))),
        is_dictated_alone=True,
    ),
    LineTypeSpec(
        ScriptElementType.SOUND_DESIGN,
        is_direction=True,
        is_sound_design=True,
        sounds=LineSounds.LIBRARY,
        spans_lines=True,
        separates_turns=True,
        editable_order=4,
        selection_cycle_order=1,
        default_tag="SFX",
        fountain_prefix="SFX: ",
        fdx_speech_paragraph_type="Sound Design",
        dictation_names=((ENGLISH, ("sound design", "sound effect")), (FRENCH, ("bruitage", "effet sonore"))),
    ),
    LineTypeSpec(
        ScriptElementType.MUSIC,
        is_direction=True,
        spans_lines=True,
        separates_turns=True,
        editable_order=5,
        selection_cycle_order=2,
        default_tag="MUS",
        fountain_prefix="MUSIC: ",
        fdx_speech_paragraph_type="Music",
        dictation_names=((ENGLISH, ("music",)), (FRENCH, ("musique",))),
    ),
    LineTypeSpec(
        ScriptElementType.PLACE,
        is_direction=True,
        is_place=True,
        spans_lines=True,
        separates_turns=True,
        editable_order=6,
        selection_cycle_order=3,
        default_tag="AMB",
        fountain_prefix="AMB: ",
        fdx_speech_paragraph_type="Place",
        dictation_names=(
            (ENGLISH, ("place and ambience", "place", "ambience")),
            (FRENCH, ("lieu et ambiance", "ambiance", "lieu")),
        ),
    ),
    LineTypeSpec(
        ScriptElementType.NOTE,
        is_note=True,
        editable_order=7,
        selection_cycle_order=7,
        type_after_return=ScriptElementType.CHARACTER,
        default_tag="NOTE",
        starts_fountain_paragraph=True,
        fdx_paragraph_type="Note",
        dictation_names=((ENGLISH, ("note",)), (FRENCH, ("note",))),
    ),
    LineTypeSpec(
        ScriptElementType.FRONT_MATTER, is_note=True, editor_type=ScriptElementType.NOTE, fdx_paragraph_type="General"
    ),
    LineTypeSpec(ScriptElementType.OTHER, editor_type=ScriptElementType.INDICATION),
)
_LINE_TYPES_BY_ELEMENT_TYPE = {line_type.element_type: line_type for line_type in _LINE_TYPES}

# The types a line goes back to after a direction, and what Return makes from a direction.
SPEECH_TYPE = ScriptElementType.DIALOG
BETWEEN_SPEECHES_TYPE = ScriptElementType.CHARACTER
# Type of a line written as plain text, said by no character (e.g. the dialog of a character exported alone).
PLAIN_TEXT_TYPE = ScriptElementType.INDICATION
# Type of a line the editor creates without knowing better, and of the first line of an empty script.
DEFAULT_LINE_TYPE = ScriptElementType.CHARACTER
FIRST_LINE_TYPE = ScriptElementType.SCENE


def get_line_type(element_type: ScriptElementType) -> LineTypeSpec:
    """What this type is and does."""
    return _LINE_TYPES_BY_ELEMENT_TYPE[element_type]


def list_line_types(
    is_kept: Callable[[LineTypeSpec], bool], order_key: str = "editable_order"
) -> tuple[ScriptElementType, ...]:
    """The types whose spec passes `is_kept`, ordered by an order field (types without that order last, as declared)."""
    kept_types = [line_type for line_type in _LINE_TYPES if is_kept(line_type)]
    kept_types.sort(key=lambda line_type: (getattr(line_type, order_key) is None, getattr(line_type, order_key) or 0))
    return tuple(line_type.element_type for line_type in kept_types)


def list_editable_types() -> tuple[ScriptElementType, ...]:
    """The types the user chooses from (Change type menu, layouts, list tabs), in their usual order."""
    return list_line_types(lambda line_type: line_type.editable_order is not None)


def list_sound_design_types() -> tuple[ScriptElementType, ...]:
    """The sound effects and ambiences of a script (what the sound library is asked for)."""
    return list_line_types(lambda line_type: line_type.is_sound_design)


def list_types_with(sounds: LineSounds) -> tuple[ScriptElementType, ...]:
    """The line types that have these sounds."""
    return list_line_types(lambda line_type: line_type.sounds is sounds)


def list_place_types() -> tuple[ScriptElementType, ...]:
    """The places and their ambiences of a script."""
    return list_line_types(lambda line_type: line_type.is_place)


def list_direction_types() -> tuple[ScriptElementType, ...]:
    """Indication, sound design, music, place: what can be inside a speech or between speeches."""
    return list_line_types(lambda line_type: line_type.is_direction)


def is_cue_type(element_type: ScriptElementType) -> bool:
    """True for a type naming a character (a cue)."""
    return get_line_type(element_type).is_cue


def is_place_type(element_type: ScriptElementType) -> bool:
    """True for a type naming a place."""
    return get_line_type(element_type).is_place


def is_dialog_type(element_type: ScriptElementType) -> bool:
    """True for a type of spoken line."""
    return get_line_type(element_type).is_dialog


def is_scene_heading_type(element_type: ScriptElementType) -> bool:
    """True for a scene heading's type."""
    return get_line_type(element_type).is_scene_heading


def is_direction_type(element_type: ScriptElementType | None) -> bool:
    """True for a direction's type (None: not a direction)."""
    return element_type is not None and get_line_type(element_type).is_direction


def is_indication_type(element_type: ScriptElementType) -> bool:
    """True for an indication's type."""
    return get_line_type(element_type).is_indication


def is_dictated_alone_type(element_type: ScriptElementType | None) -> bool:
    """True when the line's words can be dictated alone (a dialog, an indication)."""
    return element_type is not None and get_line_type(element_type).is_dictated_alone


def is_note_type(element_type: ScriptElementType) -> bool:
    """True for a note's type."""
    return get_line_type(element_type).is_note
