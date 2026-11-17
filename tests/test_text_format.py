"""Tests for the user's formatting: formats, format runs, episode rules, and how they are saved."""

from pathlib import Path

from easy_saga.core.episode.script.editing.page_layouts import (
    US_PODCAST_LAYOUT,
    build_custom_layout,
    page_layout_from_json,
    page_layout_to_json,
    with_type_formats,
)
from easy_saga.core.episode.script.editing.script_elements import (
    ScriptElement,
    analyze_script_elements,
    build_script_elements,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.project.analyzed_script_json import loaded_script_from_json, loaded_script_to_json
from easy_saga.core.episode.script.text_format import (
    EpisodeFormatting,
    FormatRun,
    TextFormat,
    clip_format_runs,
    episode_formatting_from_json,
    episode_formatting_to_json,
    text_format_from_json,
    text_format_to_json,
)

BOLD_RED = TextFormat(is_bold=True, text_color="#ff0000")


def test_a_format_merges_only_what_it_sets():
    base_format = TextFormat(font_family="Arial", is_bold=True, is_italic=True)

    merged = base_format.merged_with(TextFormat(is_bold=False, text_color="#00ff00"))

    assert merged == TextFormat(font_family="Arial", is_bold=False, is_italic=True, text_color="#00ff00")
    assert TextFormat().is_empty and not merged.is_empty


def test_formats_and_rules_survive_json():
    not_bold = TextFormat(is_bold=False, font_size=14.0)
    assert text_format_from_json(text_format_to_json(not_bold)) == not_bold  # "not bold" is kept
    formatting = (
        EpisodeFormatting()
        .with_type_format(Type.SCENE, BOLD_RED)
        .with_character_format("tyfus", TextFormat(is_italic=True))
        .with_setup_format("su_1", TextFormat(background_color="#ffff00"))
    )

    assert episode_formatting_from_json(episode_formatting_to_json(formatting)) == formatting
    assert formatting.is_layout_modified and not formatting.without_type_formats().is_layout_modified
    assert formatting.with_character_format("tyfus", TextFormat()).character_formats == {}  # empty: removed


def test_format_runs_follow_the_elements_and_back():
    elements = [
        ScriptElement(Type.CHARACTER, "Tyfus", format_runs=(FormatRun(0, 3, BOLD_RED),)),
        ScriptElement(Type.DIALOG, "Bien dormi."),
    ]

    analyzed_script = analyze_script_elements(elements, Path("episode.fountain"))

    assert analyzed_script.loaded_script.lines[0].format_runs == (FormatRun(0, 3, BOLD_RED),)
    assert build_script_elements(analyzed_script)[0].format_runs == (FormatRun(0, 3, BOLD_RED),)
    assert clip_format_runs((FormatRun(2, 8, BOLD_RED),), 5, 10) == (FormatRun(0, 3, BOLD_RED),)


def test_a_modified_layout_keeps_its_type_formats_as_a_custom_layout():
    modified_layout = with_type_formats(US_PODCAST_LAYOUT, {Type.SCENE: BOLD_RED})

    custom_layout = build_custom_layout(modified_layout, (), "Mon format")

    assert custom_layout.text_formats == {Type.SCENE: BOLD_RED}
    assert page_layout_from_json(page_layout_to_json(custom_layout)) == custom_layout
    assert US_PODCAST_LAYOUT.text_formats == {}  # the built-in layout does not change


def test_the_format_runs_of_a_line_are_saved_with_the_script():
    elements = [ScriptElement(Type.CHARACTER, "Tyfus", format_runs=(FormatRun(0, 3, BOLD_RED),))]
    loaded_script = analyze_script_elements(elements, Path("episode.fountain")).loaded_script

    assert loaded_script_from_json(loaded_script_to_json(loaded_script)) == loaded_script
