"""Tests for script elements on the clipboard: JSON round trip and partial lines."""

from easy_saga.core.episode.script.editing.script_element_clipboard import (
    clip_element,
    read_elements_json,
    write_elements_json,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.script_line import TextRun

DIALOG_WITH_WHISPER = ScriptElement(
    ScriptElementType.DIALOG,
    "Viens (chuchotant) vite !",
    inline_segments=(InlineSegment(6, 18, ScriptElementType.INDICATION),),
    runs=(TextRun(0, 5, is_bold=True, font_family="Arial", font_size=12.0),),
)


def test_elements_survive_a_json_round_trip():
    script_elements = [
        ScriptElement(ScriptElementType.CHARACTER, "NELI", is_centered=True),
        DIALOG_WITH_WHISPER,
        ScriptElement(ScriptElementType.SOUND_DESIGN, "Porte", is_in_speech=True, is_indented=True),
    ]

    assert read_elements_json(write_elements_json(script_elements)) == script_elements


def test_text_that_is_not_elements_gives_nothing():
    assert read_elements_json("plain text") == []
    assert read_elements_json('[{"type": "unknown", "text": "x"}]') == []
    assert read_elements_json('{"type": "dialog"}') == []


def test_clipping_a_line_keeps_the_typed_words_inside_the_selection():
    clipped_element = clip_element(DIALOG_WITH_WHISPER, 3, 12)

    assert clipped_element.text == "ns (chuch"
    assert clipped_element.element_type == ScriptElementType.DIALOG
    assert clipped_element.inline_segments == (InlineSegment(3, 9, ScriptElementType.INDICATION),)
    assert clipped_element.runs == (TextRun(0, 2, is_bold=True, font_family="Arial", font_size=12.0),)
