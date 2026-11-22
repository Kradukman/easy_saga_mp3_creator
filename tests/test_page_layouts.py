"""Page layouts: a built-in layout modified by its type formats becomes a custom layout, kept in JSON."""

from easy_saga.core.episode.script.editing.page_layouts import (
    US_PODCAST_LAYOUT,
    build_custom_layout,
    page_layout_from_json,
    page_layout_to_json,
    with_type_formats,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from text_format_fixtures import BOLD_RED


def test_a_modified_layout_keeps_its_type_formats_as_a_custom_layout():
    modified_layout = with_type_formats(US_PODCAST_LAYOUT, {Type.SCENE: BOLD_RED})

    custom_layout = build_custom_layout(modified_layout, (), "Mon format")

    assert custom_layout.text_formats == {Type.SCENE: BOLD_RED}
    assert page_layout_from_json(page_layout_to_json(custom_layout)) == custom_layout
    assert US_PODCAST_LAYOUT.text_formats == {}  # the built-in layout does not change
