"""Tests for turning an episode's formatting into a layout ("Save layout")."""

from easy_saga.core.episode.script.editing.layout_formats import (
    LineTypeFormat,
    build_layout_with_formatting,
    list_line_type_formats,
    without_whole_line_formats,
)
from easy_saga.core.episode.script.editing.page_layouts import (
    US_PODCAST_LAYOUT,
    build_custom_layout,
    page_layout_from_json,
    page_layout_to_json,
)
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat

RED = TextFormat(text_color="#ff0000")
BOLD = TextFormat(is_bold=True)
ITALIC = TextFormat(is_italic=True)

ELEMENTS = [
    ScriptElement(Type.INDICATION, "Il entre", format_runs=(FormatRun(0, 8, RED),)),
    ScriptElement(Type.CHARACTER, "Joe"),
    ScriptElement(Type.DIALOG, "Salut tout le monde", format_runs=(FormatRun(0, 5, BOLD),)),  # some letters only
    ScriptElement(Type.INDICATION, "Il sort", format_runs=(FormatRun(0, 7, BOLD),)),
    ScriptElement(Type.INDICATION, "Il revient", format_runs=(FormatRun(0, 10, RED),)),
]


def test_the_formats_of_each_line_type_are_listed_with_an_example():
    formats_by_type = list_line_type_formats(ELEMENTS, {Type.SCENE: ITALIC})

    assert formats_by_type == {
        Type.SCENE: [LineTypeFormat(ITALIC, "", 0)],
        Type.INDICATION: [LineTypeFormat(RED, "Il entre", 2), LineTypeFormat(BOLD, "Il sort", 1)],
    }


def test_whole_line_formats_are_removed_all_or_only_the_layout_one():
    assert without_whole_line_formats(ELEMENTS, Type.INDICATION, {}, only_format=RED) == {0: (), 4: ()}
    assert without_whole_line_formats(ELEMENTS, Type.INDICATION, {}) == {0: (), 3: (), 4: ()}


def test_a_line_format_is_compared_as_shown_over_its_type_format():
    formats_by_type = list_line_type_formats(ELEMENTS, {Type.INDICATION: RED})

    assert formats_by_type[Type.INDICATION] == [
        LineTypeFormat(RED, "Il entre", 2),  # the type's format: the red lines show nothing else
        LineTypeFormat(TextFormat(is_bold=True, text_color="#ff0000"), "Il sort", 1),
    ]


def test_a_layout_keeps_type_character_and_setup_formats():
    layout = build_layout_with_formatting(US_PODCAST_LAYOUT, {Type.INDICATION: RED}, {"joe": BOLD}, {"su_1": ITALIC})
    assert build_layout_with_formatting(layout, {Type.INDICATION: BOLD}, {}, {}).text_formats == {
        Type.INDICATION: BOLD
    }  # replaced

    custom_layout = build_custom_layout(layout, (), "Mon format")

    assert (custom_layout.text_formats, custom_layout.character_formats, custom_layout.setup_formats) == (
        {Type.INDICATION: RED},
        {"joe": BOLD},
        {"su_1": ITALIC},
    )
    assert page_layout_from_json(page_layout_to_json(custom_layout)) == custom_layout
