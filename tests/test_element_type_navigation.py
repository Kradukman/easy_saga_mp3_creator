"""Tests for the Return / Tab rules of the script editor."""

from easy_saga.core.episode.script.editing.element_type_navigation import (
    get_next_inline_type,
    get_next_selection_type,
    get_next_type_in_cycle,
    get_origin_of_new_line,
    get_type_after_return,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type


def test_return_alternates_character_and_dialog():
    assert get_type_after_return(Type.CHARACTER, Type.CHARACTER, False) == Type.DIALOG
    assert get_type_after_return(Type.DIALOG, Type.DIALOG, False) == Type.CHARACTER
    assert get_type_after_return(Type.SCENE, None, False) == Type.INDICATION


def test_return_after_a_tabbed_direction_goes_back_to_its_origin():
    # Character -> Return (Dialog) -> Tab (Indication) -> Return -> Dialog.
    indication_type, is_in_speech = get_next_type_in_cycle(Type.DIALOG, Type.DIALOG, False, 1)
    assert (indication_type, is_in_speech) == (Type.INDICATION, True)
    assert get_type_after_return(indication_type, Type.DIALOG, is_in_speech) == Type.DIALOG
    # Dialog -> Return (Character) -> Tab (Indication) -> Return -> Character.
    indication_type, is_in_speech = get_next_type_in_cycle(Type.CHARACTER, Type.CHARACTER, False, 1)
    assert (indication_type, is_in_speech) == (Type.INDICATION, False)
    assert get_type_after_return(indication_type, Type.CHARACTER, is_in_speech) == Type.CHARACTER


def test_loaded_directions_return_to_dialog_only_inside_a_speech():
    assert get_type_after_return(Type.SOUND_DESIGN, None, True) == Type.DIALOG
    assert get_type_after_return(Type.SOUND_DESIGN, None, False) == Type.CHARACTER


def test_tab_cycles_through_the_directions_and_back():
    visited_types = [Type.DIALOG]
    for _step in range(5):
        visited_types.append(get_next_type_in_cycle(visited_types[-1], Type.DIALOG, False, 1)[0])
    assert visited_types == [Type.DIALOG, Type.INDICATION, Type.SOUND_DESIGN, Type.MUSIC, Type.PLACE, Type.DIALOG]
    assert get_next_type_in_cycle(Type.DIALOG, Type.DIALOG, False, -1)[0] == Type.PLACE


def test_tab_on_a_selection():
    assert get_next_inline_type(None, 1) == Type.INDICATION
    assert get_next_inline_type(Type.MUSIC, 1) == Type.PLACE
    assert get_next_inline_type(Type.PLACE, 1) is None
    assert get_next_inline_type(None, -1) == Type.PLACE
    assert get_next_selection_type(Type.DIALOG, 1) == Type.SCENE
    assert get_next_selection_type(Type.NOTE, 1) == Type.INDICATION


def test_indication_after_a_heading_cycles_and_returns_to_character():
    new_line_origin = get_origin_of_new_line(get_type_after_return(Type.SCENE, Type.SCENE, False))
    assert new_line_origin == Type.CHARACTER
    assert get_next_type_in_cycle(Type.INDICATION, new_line_origin, False, 1) == (Type.SOUND_DESIGN, False)
    assert get_type_after_return(Type.SOUND_DESIGN, new_line_origin, False) == Type.CHARACTER
