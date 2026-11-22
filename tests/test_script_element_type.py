"""The script element types: old saved values still read."""

from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type


def test_the_old_chapter_type_value_reads_as_a_scene():
    assert Type("chapter") is Type.SCENE  # projects saved before "chapter" became "scene"
