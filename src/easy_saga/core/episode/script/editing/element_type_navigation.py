"""Which element type comes next in the script editor, when the user presses Return or Tab.

Each editor line has a type and an origin: the type it was created with by Return,
before any Tab. Return after a direction goes back to that origin, so:
- Character, Return (Dialog), Tab (Indication in the speech), Return -> Dialog;
- Dialog, Return (Character), Tab (Indication between speeches), Return -> Character.
"""

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import DIRECTION_TYPES

# Type of the new line created by Return, for the non-direction types.
_TYPE_AFTER_RETURN = {
    ScriptElementType.CHARACTER: ScriptElementType.DIALOG,
    ScriptElementType.DIALOG: ScriptElementType.CHARACTER,
    ScriptElementType.CHAPTER: ScriptElementType.INDICATION,
    ScriptElementType.NOTE: ScriptElementType.CHARACTER,
}
# Tab on selected whole lines: same order as the "Change type" menu, directions first.
_SELECTION_TYPE_CYCLE = (
    ScriptElementType.INDICATION,
    ScriptElementType.SOUND_DESIGN,
    ScriptElementType.MUSIC,
    ScriptElementType.CHARACTER,
    ScriptElementType.DIALOG,
    ScriptElementType.CHAPTER,
    ScriptElementType.NOTE,
)
# Tab on selected words in a line: they become a direction, then back to the line's own type (None).
_INLINE_TYPE_CYCLE = (None, *DIRECTION_TYPES)


def get_origin_type(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool
) -> ScriptElementType:
    """The type a line goes back to: its origin, else its own type, else (a loaded direction) from its place."""
    if origin_type is not None:
        return origin_type
    if element_type not in DIRECTION_TYPES:
        return element_type
    return ScriptElementType.DIALOG if is_in_speech else ScriptElementType.CHARACTER


def get_type_after_return(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool
) -> ScriptElementType:
    """Type of the line created by Return at the end of a line."""
    if element_type in DIRECTION_TYPES:
        origin = get_origin_type(element_type, origin_type, is_in_speech)
        return origin if origin in (ScriptElementType.CHARACTER, ScriptElementType.DIALOG) else ScriptElementType.CHARACTER
    return _TYPE_AFTER_RETURN.get(element_type, ScriptElementType.CHARACTER)


def get_origin_of_new_line(element_type: ScriptElementType) -> ScriptElementType:
    """Origin of a line created by Return: a direction (after a heading) is between speeches."""
    return ScriptElementType.CHARACTER if element_type in DIRECTION_TYPES else element_type


def get_next_type_in_cycle(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool, step: int
) -> tuple[ScriptElementType, bool]:
    """Tab (step 1) / Shift+Tab (step -1) on a line: origin -> Indication -> Sound design -> Music -> origin.

    Returns the new type and whether it is a direction inside a speech (a Dialog line turned into a direction).
    """
    origin = get_origin_type(element_type, origin_type, is_in_speech)
    type_cycle = (origin, *(direction_type for direction_type in DIRECTION_TYPES if direction_type != origin))
    current_position = type_cycle.index(element_type) if element_type in type_cycle else 0
    next_type = type_cycle[(current_position + step) % len(type_cycle)]
    is_next_in_speech = next_type in DIRECTION_TYPES and origin == ScriptElementType.DIALOG
    return next_type, is_next_in_speech


def get_next_selection_type(element_type: ScriptElementType, step: int) -> ScriptElementType:
    """Tab on selected whole lines: the next type of the "Change type" list."""
    current_position = _SELECTION_TYPE_CYCLE.index(element_type) if element_type in _SELECTION_TYPE_CYCLE else -1
    return _SELECTION_TYPE_CYCLE[(current_position + step) % len(_SELECTION_TYPE_CYCLE)]


def get_next_inline_type(inline_type: ScriptElementType | None, step: int) -> ScriptElementType | None:
    """Tab on selected words: Indication -> Sound design -> Music -> back to the line's type (None)."""
    current_position = _INLINE_TYPE_CYCLE.index(inline_type) if inline_type in _INLINE_TYPE_CYCLE else 0
    return _INLINE_TYPE_CYCLE[(current_position + step) % len(_INLINE_TYPE_CYCLE)]
