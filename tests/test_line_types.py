"""Tests for the line type catalog: every type is described once, and the lists built from it."""

from easy_saga.core.episode.script.line_types import (
    get_line_type,
    is_direction_type,
    list_direction_types,
    list_editable_types,
    list_place_types,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type


def test_every_line_type_is_in_the_catalog():
    assert {get_line_type(element_type).element_type for element_type in Type} == set(Type)


def test_the_lists_follow_the_catalog_order():
    assert list_editable_types() == (
        Type.SCENE,
        Type.CHARACTER,
        Type.DIALOG,
        Type.INDICATION,
        Type.SOUND_DESIGN,
        Type.MUSIC,
        Type.PLACE,
        Type.NOTE,
    )
    assert list_direction_types() == (Type.INDICATION, Type.SOUND_DESIGN, Type.MUSIC, Type.PLACE)
    assert list_place_types() == (Type.PLACE,)
    assert not is_direction_type(None)


def test_imported_types_are_shown_as_editable_ones():
    assert get_line_type(Type.FRONT_MATTER).shown_as == Type.NOTE
    assert get_line_type(Type.OTHER).shown_as == Type.INDICATION
    assert get_line_type(Type.DIALOG).shown_as == Type.DIALOG


def test_spoken_types_and_return_rules():
    assert get_line_type(Type.CHARACTER).is_spoken and get_line_type(Type.DIALOG).is_spoken
    assert not get_line_type(Type.INDICATION).is_spoken
    assert get_line_type(Type.SCENE).type_after_return == Type.INDICATION
    assert get_line_type(Type.CHARACTER).type_after_return == Type.DIALOG
