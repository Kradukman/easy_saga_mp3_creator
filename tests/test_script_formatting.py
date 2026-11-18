"""Tests for where a format goes: letters, a character's cues, a setup's cues, a line type (with the questions)."""

from dataclasses import replace

from PySide6.QtGui import QTextCursor

from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups
from easy_saga.ui.episode.script import script_formatting as script_formatting_module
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


def _answer(monkeypatch, *answers: str) -> list:
    """The next questions get these answers; returns the targets offered each time."""
    offered_targets = []
    queued_answers = list(answers)

    def fake_ask(_parent, targets):
        offered_targets.append([key for key, _text in targets])
        return queued_answers.pop(0)

    monkeypatch.setattr(script_formatting_module, "ask_format_target", fake_ask)
    return offered_targets


def test_the_first_format_of_a_cue_goes_to_every_cue_of_the_character(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    offered_targets = _answer(monkeypatch)
    _select(script_editor, 5, 0)  # Olrich

    script_formatting.apply_text_format(BOLD)

    assert offered_targets == []  # no question the first time
    assert script_formatting.formatting.character_formats == {"olrich": BOLD}
    assert _shown_format(script_editor, 5).is_bold and not _shown_format(script_editor, 3).is_bold


def test_a_second_format_asks_and_can_stay_on_this_line(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    _answer(monkeypatch, THIS_LINE)
    _select(script_editor, 3, 0)
    script_formatting.set_formatting(script_formatting.formatting.with_character_format("jerefa", BOLD))

    script_formatting.apply_text_format(ITALIC)

    assert script_formatting.formatting.character_formats == {"jerefa": BOLD}
    assert script_editor.get_elements()[3].format_runs == (FormatRun(0, 6, ITALIC),)
    assert _shown_format(script_editor, 1).is_bold and not _shown_format(script_editor, 1).is_italic


def test_a_cue_with_a_setup_offers_the_setup(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    offered_targets = _answer(monkeypatch, ALL_SETUP_LINES)
    _select(script_editor, 1, 0, 6)  # "Jerefa" in "Jerefa VO"

    script_formatting.apply_text_format(ITALIC)

    assert offered_targets == [[THIS_LINE, ALL_CHARACTER_LINES, ALL_SETUP_LINES, ALL_TYPE_LINES]]
    assert script_formatting.formatting.setup_formats == {"su_1": ITALIC}
    assert _shown_format(script_editor, 1, 8).is_italic  # the whole VO cue
    assert not _shown_format(script_editor, 3).is_italic  # Jerefa without VO


def test_a_whole_line_asks_and_can_change_the_layout(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    _answer(monkeypatch, ALL_TYPE_LINES, THIS_LINE)
    _select(script_editor, 2, 0)  # the whole dialog line

    script_formatting.apply_text_format(TextFormat(text_color="#ff0000"))

    assert script_formatting.formatting.type_formats == {Type.DIALOG: TextFormat(text_color="#ff0000")}
    _select(script_editor, 0, 0)  # the whole scene line, this line only
    script_formatting.apply_text_format(BOLD)
    assert script_editor.get_elements()[0].format_runs == (FormatRun(0, 11, BOLD),)
    assert (
        not script_formatting.formatting.is_layout_modified
        or Type.SCENE not in script_formatting.formatting.type_formats
    )


def test_letters_inside_a_line_are_formatted_without_a_question(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    offered_targets = _answer(monkeypatch)
    _select(script_editor, 4, 0, 3)

    script_formatting.apply_text_format(BOLD)

    assert offered_targets == []
    assert script_editor.get_elements()[4].format_runs == (FormatRun(0, 3, BOLD),)


def test_a_layout_character_format_is_drawn_and_counts_as_a_first_format(qtbot, monkeypatch):
    script_editor, script_formatting = _build(qtbot)
    offered_targets = _answer(monkeypatch, ALL_CHARACTER_LINES)
    script_formatting.set_layout(replace(US_PODCAST_LAYOUT, character_formats={"olrich": BOLD}))
    assert _shown_format(script_editor, 5).is_bold

    _select(script_editor, 5, 0)
    script_formatting.apply_text_format(ITALIC)

    assert offered_targets  # the layout's format was there: the user is asked
    assert script_formatting.formatting.character_formats == {"olrich": TextFormat(is_bold=True, is_italic=True)}
