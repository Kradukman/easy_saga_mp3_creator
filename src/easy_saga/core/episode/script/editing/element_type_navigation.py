"""Which element type comes next in the script editor, when the user presses Return or Tab.

Each editor line has a type and an origin: the type it was created with by Return,
before any Tab. Return after a direction goes back to that origin, so:
- Character, Return (Dialog), Tab (Indication in the speech), Return -> Dialog;
- Dialog, Return (Character), Tab (Indication between speeches), Return -> Character.
"""

from easy_saga.core.episode.script.line_types import (
    BETWEEN_SPEECHES_TYPE,
    SPEECH_TYPE,
    get_line_type,
    is_direction_type,
    list_direction_types,
    list_line_types,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType

# Tab on selected whole lines: directions first, then the other types (the catalog's cycle order).
_SELECTION_TYPE_CYCLE = list_line_types(
    lambda line_type: line_type.selection_cycle_order is not None, "selection_cycle_order"
)
# Tab on selected words in a line: they become a direction, then back to the line's own type (None).
_INLINE_TYPE_CYCLE = (None, *list_direction_types())


def get_origin_type(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool
) -> ScriptElementType:
    """The type a line goes back to: its origin, else its own type, else (a loaded direction) from its place."""
    if origin_type is not None:
        return origin_type
    if not is_direction_type(element_type):
        return element_type
    return SPEECH_TYPE if is_in_speech else BETWEEN_SPEECHES_TYPE


def get_type_after_return(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool
) -> ScriptElementType:
    """Type of the line created by Return at the end of a line."""
    if is_direction_type(element_type):
        origin = get_origin_type(element_type, origin_type, is_in_speech)
        return origin if get_line_type(origin).is_spoken else BETWEEN_SPEECHES_TYPE
    return get_line_type(element_type).type_after_return or BETWEEN_SPEECHES_TYPE


def get_origin_of_new_line(element_type: ScriptElementType) -> ScriptElementType:
    """Origin of a line created by Return: a direction (after a heading) is between speeches."""
    return BETWEEN_SPEECHES_TYPE if is_direction_type(element_type) else element_type


def get_next_type_in_cycle(
    element_type: ScriptElementType, origin_type: ScriptElementType | None, is_in_speech: bool, step: int
) -> tuple[ScriptElementType, bool]:
    """Tab (step 1) / Shift+Tab (step -1) on a line: origin -> Indication -> Sound design -> Music -> origin.

    Returns the new type and whether it is a direction inside a speech (a Dialog line turned into a direction).
    """
    origin = get_origin_type(element_type, origin_type, is_in_speech)
    type_cycle = (origin, *(direction_type for direction_type in list_direction_types() if direction_type != origin))
    current_position = type_cycle.index(element_type) if element_type in type_cycle else 0
    next_type = type_cycle[(current_position + step) % len(type_cycle)]
    is_next_in_speech = is_direction_type(next_type) and get_line_type(origin).is_dialog
    return next_type, is_next_in_speech


def get_next_selection_type(element_type: ScriptElementType, step: int) -> ScriptElementType:
    """Tab on selected whole lines: the next type of the "Change type" list."""
    current_position = _SELECTION_TYPE_CYCLE.index(element_type) if element_type in _SELECTION_TYPE_CYCLE else -1
    return _SELECTION_TYPE_CYCLE[(current_position + step) % len(_SELECTION_TYPE_CYCLE)]


def get_next_inline_type(inline_type: ScriptElementType | None, step: int) -> ScriptElementType | None:
    """Tab on selected words: Indication -> Sound design -> Music -> back to the line's type (None)."""
    current_position = _INLINE_TYPE_CYCLE.index(inline_type) if inline_type in _INLINE_TYPE_CYCLE else 0
    return _INLINE_TYPE_CYCLE[(current_position + step) % len(_INLINE_TYPE_CYCLE)]
