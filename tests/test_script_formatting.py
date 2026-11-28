"""Tests for where a format goes: letters, a character's cues, a setup's cues, a line type (the "Apply to" choice)."""

from dataclasses import replace

from PySide6.QtGui import QTextCursor

from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.script_formatting import (
    ALL_CHARACTER_LINES,
    ALL_SETUP_LINES,
    ALL_TYPE_LINES,
    THIS_LINE,
    ScriptFormatting,
)

BOLD = TextFormat(is_bold=True)
ITALIC = TextFormat(is_italic=True)
SPEAKERS_BY_ELEMENT = {1: ["Jerefa"], 3: ["Jerefa"], 5: ["Olrich"]}


def _build(qtbot) -> tuple[ScriptEditor, ScriptFormatting]:
    script_editor = ScriptEditor()
    qtbot.addWidget(script_editor)
    script_editor.set_elements(
        [
            ScriptElement(Type.SCENE, "SEQUENCE 01"),
            ScriptElement(Type.CHARACTER, "Jerefa VO"),
            ScriptElement(Type.DIALOG, "Bienvenue."),
            ScriptElement(Type.CHARACTER, "Jerefa"),
            ScriptElement(Type.DIALOG, "Bonjour."),
            ScriptElement(Type.CHARACTER, "Olrich"),
            ScriptElement(Type.DIALOG, "Salut."),
        ]
    )
    script_formatting = ScriptFormatting(
        script_editor, lambda element_index: SPEAKERS_BY_ELEMENT.get(element_index, []), script_editor
    )
    jerefa = ProjectCharacter("ch_1", "Jerefa", recording_setups=(RecordingSetup("su_1", "VO", ("vo",)),))
    vo_line = CharacterLine("ep_1", "Episode 1", 1, 2, "Jerefa VO", "Bienvenue.", ("vo",), ("VO",), "su_1")
    script_formatting.set_recording_setups(EpisodeRecordingSetups((jerefa,), {"ch_1": (vo_line,)}))
    return script_editor, script_formatting


def _select(script_editor: ScriptEditor, element_index: int, start: int, end: int | None = None) -> None:
    block = script_editor.list_element_blocks()[element_index]
    selection_cursor = QTextCursor(block)
    selection_cursor.setPosition(block.position() + start)
    selection_cursor.setPosition(
        block.position() + (len(block.text()) if end is None else end), QTextCursor.MoveMode.KeepAnchor
    )
    script_editor.setTextCursor(selection_cursor)


def _shown_format(script_editor: ScriptEditor, element_index: int, position: int = 0) -> TextFormat:
    _select(script_editor, element_index, position, position + 1)
    return script_editor.get_shown_format_at_cursor()


def _list_target_keys(script_formatting: ScriptFormatting) -> list[str]:
    return [target_key for target_key, _text in script_formatting.list_targets_at_cursor()]


def test_a_format_on_a_cue_stays_on_the_line_by_default_without_a_question(qtbot):
    script_editor, script_formatting = _build(qtbot)
    _select(script_editor, 5, 0)  # Olrich

    script_formatting.apply_text_format(BOLD)

    assert script_formatting.formatting.character_formats == {}
    assert script_editor.get_elements()[5].format_runs == (FormatRun(0, 6, BOLD),)


def test_all_lines_of_the_character_formats_every_cue_and_merges_with_the_layout(qtbot):
    script_editor, script_formatting = _build(qtbot)
    script_formatting.set_layout(replace(US_PODCAST_LAYOUT, character_formats={"olrich": BOLD}))
    assert _shown_format(script_editor, 5).is_bold
    script_formatting.chosen_target = ALL_CHARACTER_LINES

    _select(script_editor, 5, 0)
    script_formatting.apply_text_format(ITALIC)

    assert script_formatting.formatting.character_formats == {"olrich": TextFormat(is_bold=True, is_italic=True)}


def test_a_cue_with_a_setup_offers_the_setup(qtbot):
    script_editor, script_formatting = _build(qtbot)
    script_formatting.chosen_target = ALL_SETUP_LINES
    _select(script_editor, 1, 0, 6)  # "Jerefa" in "Jerefa VO"

    assert _list_target_keys(script_formatting) == [THIS_LINE, ALL_CHARACTER_LINES, ALL_SETUP_LINES, ALL_TYPE_LINES]
    script_formatting.apply_text_format(ITALIC)

    assert script_formatting.formatting.setup_formats == {"su_1": ITALIC}
    assert _shown_format(script_editor, 1, 8).is_italic  # the whole VO cue
    assert not _shown_format(script_editor, 3).is_italic  # Jerefa without VO


def test_a_setup_choice_falls_back_to_the_character_then_to_the_line(qtbot):
    script_editor, script_formatting = _build(qtbot)
    script_formatting.chosen_target = ALL_SETUP_LINES
    _select(script_editor, 3, 0)  # Jerefa, normal voice: no setup
    targets = script_formatting.list_targets_at_cursor()
    assert script_formatting.get_effective_target(targets) == ALL_CHARACTER_LINES

    _select(script_editor, 2, 0)  # a whole dialog line: no character
    targets = script_formatting.list_targets_at_cursor()
    assert [key for key, _text in targets] == [THIS_LINE, ALL_TYPE_LINES]
    assert script_formatting.get_effective_target(targets) == THIS_LINE


def test_all_lines_of_a_type_changes_the_layout(qtbot):
    script_editor, script_formatting = _build(qtbot)
    script_formatting.chosen_target = ALL_TYPE_LINES
    _select(script_editor, 2, 0)  # the whole dialog line

    script_formatting.apply_text_format(TextFormat(text_color="#ff0000"))

    assert script_formatting.formatting.type_formats == {Type.DIALOG: TextFormat(text_color="#ff0000")}
    script_formatting.chosen_target = THIS_LINE
    _select(script_editor, 0, 0)  # the whole scene line, this line only
    script_formatting.apply_text_format(BOLD)
    assert script_editor.get_elements()[0].format_runs == (FormatRun(0, 11, BOLD),)
    assert Type.SCENE not in script_formatting.formatting.type_formats


def test_letters_inside_a_line_are_only_those_letters(qtbot):
    script_editor, script_formatting = _build(qtbot)
    script_formatting.chosen_target = ALL_TYPE_LINES
    _select(script_editor, 4, 0, 3)

    assert script_formatting.list_targets_at_cursor() == []
    script_formatting.apply_text_format(BOLD)

    assert script_editor.get_elements()[4].format_runs == (FormatRun(0, 3, BOLD),)
    assert script_formatting.formatting.type_formats == {}


def test_the_same_recording_setups_again_do_not_draw_the_script_again(qtbot, monkeypatch):
    """Given again at each key typed: drawing the whole script each time froze the typing."""
    script_editor, script_formatting = _build(qtbot)
    drawings = []
    monkeypatch.setattr(script_editor, "set_name_formats", lambda *formats: drawings.append(formats))
    jerefa = ProjectCharacter("ch_1", "Jerefa", recording_setups=(RecordingSetup("su_1", "VO", ("vo",)),))
    vo_line = CharacterLine("ep_1", "Episode 1", 1, 2, "Jerefa VO", "Bienvenue.", ("vo",), ("VO",), "su_1")

    script_formatting.set_recording_setups(EpisodeRecordingSetups((jerefa,), {"ch_1": (vo_line,)}))
    assert drawings == []

    script_formatting.change_formatting(replace(script_formatting.formatting, setup_formats={"su_1": ITALIC}))
    assert len(drawings) == 1
