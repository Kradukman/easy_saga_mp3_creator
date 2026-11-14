"""Tests for the script editor: Return / Tab between types, typed words, completion, layouts."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QTextCursor

from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.ui.episode.script.editor.editor_block_properties import read_line_state
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.core.episode.script.editing.page_layouts import BBC_RADIO_LAYOUT, US_PODCAST_LAYOUT


def _build_editor(qtbot, script_elements: list[ScriptElement]) -> ScriptEditor:
    script_editor = ScriptEditor()
    qtbot.addWidget(script_editor)
    script_editor.set_elements(script_elements)
    script_editor.moveCursor(QTextCursor.MoveOperation.End)
    return script_editor


def _type_line(qtbot, script_editor: ScriptEditor, text: str) -> None:
    qtbot.keyClicks(script_editor, text)


def _press(qtbot, script_editor: ScriptEditor, key: Qt.Key, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    qtbot.keyClick(script_editor, key, modifier)


def _types(script_editor: ScriptEditor) -> list[Type]:
    return [script_element.element_type for script_element in script_editor.get_elements()]


def test_return_alternates_character_and_dialog(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe")])
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _type_line(qtbot, script_editor, "Anyone here?")
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _type_line(qtbot, script_editor, "Lala")
    assert script_editor.get_elements() == [
        ScriptElement(Type.CHARACTER, "Joe"),
        ScriptElement(Type.DIALOG, "Anyone here?"),
        ScriptElement(Type.CHARACTER, "Lala"),
    ]


def test_direction_inside_a_speech_returns_to_dialog(qtbot):
    # Character -> Return (Dialog) -> Tab (Indication) -> Return -> Dialog.
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe")])
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _press(qtbot, script_editor, Qt.Key.Key_Tab)
    _type_line(qtbot, script_editor, "whispering")
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _type_line(qtbot, script_editor, "Hello.")
    assert script_editor.get_elements() == [
        ScriptElement(Type.CHARACTER, "Joe"),
        ScriptElement(Type.INDICATION, "whispering", is_in_speech=True),
        ScriptElement(Type.DIALOG, "Hello."),
    ]


def test_direction_between_speeches_returns_to_character(qtbot):
    # Dialog -> Return (Character) -> Tab (Indication) -> Return -> Character.
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi.")])
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _press(qtbot, script_editor, Qt.Key.Key_Tab)
    _type_line(qtbot, script_editor, "They leave")
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    _type_line(qtbot, script_editor, "Lala")
    assert _types(script_editor) == [Type.CHARACTER, Type.DIALOG, Type.INDICATION, Type.CHARACTER]
    assert script_editor.get_elements()[2].is_in_speech is False


def test_tab_cycles_the_line_type_and_shift_tab_goes_back(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Boom")])
    visited_types = []
    for _step in range(4):
        _press(qtbot, script_editor, Qt.Key.Key_Tab)
        visited_types.append(_types(script_editor)[1])
    assert visited_types == [Type.INDICATION, Type.SOUND_DESIGN, Type.MUSIC, Type.DIALOG]
    _press(qtbot, script_editor, Qt.Key.Key_Backtab)
    assert _types(script_editor)[1] == Type.MUSIC


def test_tab_on_selected_words_types_them_and_undo_reverts(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi (sighs) you.")])
    text_cursor = script_editor.textCursor()
    dialog_position = script_editor.document().findBlockByNumber(1).position()
    text_cursor.setPosition(dialog_position + 3)
    text_cursor.setPosition(dialog_position + 10, QTextCursor.MoveMode.KeepAnchor)
    script_editor.setTextCursor(text_cursor)

    _press(qtbot, script_editor, Qt.Key.Key_Tab)

    assert script_editor.get_elements()[1].inline_segments == (InlineSegment(3, 10, Type.INDICATION),)
    script_editor.undo()
    assert script_editor.get_elements()[1].inline_segments == ()


def test_tab_on_selected_lines_retypes_them(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "One"), ScriptElement(Type.DIALOG, "Two")])
    script_editor.selectAll()
    _press(qtbot, script_editor, Qt.Key.Key_Tab)
    assert _types(script_editor) == [Type.CHAPTER, Type.CHAPTER]


def test_return_in_the_middle_splits_and_keeps_the_type(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Hello world")])
    text_cursor = script_editor.textCursor()
    text_cursor.setPosition(5)
    script_editor.setTextCursor(text_cursor)
    _press(qtbot, script_editor, Qt.Key.Key_Return)
    assert script_editor.get_elements() == [ScriptElement(Type.DIALOG, "Hello"), ScriptElement(Type.DIALOG, " world")]


def test_type_change_is_undone_with_the_standard_shortcut(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Boom")])
    _press(qtbot, script_editor, Qt.Key.Key_Tab)
    assert _types(script_editor) == [Type.INDICATION]
    qtbot.keySequence(script_editor, QKeySequence(QKeySequence.StandardKey.Undo))
    assert _types(script_editor) == [Type.DIALOG]


def test_character_lines_propose_known_names(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Hi.")])
    script_editor.set_character_names(("Coquelicot", "Jerefa"))
    script_editor.show()
    _press(qtbot, script_editor, Qt.Key.Key_Return)  # Dialog -> Character
    _type_line(qtbot, script_editor, "coq")
    assert script_editor._completer.popup().isVisible()
    script_editor._completer.activated[str].emit("Coquelicot")
    assert script_editor.get_elements()[-1:] == [ScriptElement(Type.CHARACTER, "Coquelicot")]
    assert read_line_state(script_editor.textCursor().block()).element_type == Type.DIALOG


def test_layout_change_moves_the_lines_but_keeps_the_elements(qtbot):
    script_elements = [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi.")]
    script_editor = _build_editor(qtbot, script_elements)
    us_character_indent = script_editor.document().firstBlock().blockFormat().leftMargin()
    script_editor.set_page_layout(BBC_RADIO_LAYOUT)
    assert script_editor.document().firstBlock().blockFormat().leftMargin() < us_character_indent
    assert script_editor.get_elements() == script_elements
    assert BBC_RADIO_LAYOUT.tags[Type.SOUND_DESIGN] == "F/X" and US_PODCAST_LAYOUT.tags[Type.SOUND_DESIGN] == "SFX"
