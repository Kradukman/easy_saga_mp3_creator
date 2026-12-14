"""Tests for the script editor: Return / Tab between types, typed words, completion, layouts."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QTextCursor

from easy_saga.core.episode.script.editing.dictation_commands import DictatedLine
from easy_saga.core.episode.script.editing.page_layouts import BBC_RADIO_LAYOUT, US_PODCAST_LAYOUT
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.ui.episode.script.editor import script_editor as script_editor_module
from easy_saga.ui.episode.script.editor.editor_block_properties import read_line_state
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor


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


def test_return_alternates_character_and_dialog_when_typing(qtbot):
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
    for _step in range(5):
        _press(qtbot, script_editor, Qt.Key.Key_Tab)
        visited_types.append(_types(script_editor)[1])
    assert visited_types == [Type.INDICATION, Type.SOUND_DESIGN, Type.MUSIC, Type.PLACE, Type.DIALOG]
    _press(qtbot, script_editor, Qt.Key.Key_Backtab)
    assert _types(script_editor)[1] == Type.PLACE


def test_tab_on_selected_words_types_them_and_undo_reverts(qtbot):
    script_editor = _build_editor(
        qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi (sighs) you.")]
    )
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
    assert _types(script_editor) == [Type.SCENE, Type.SCENE]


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


def _dictate(script_editor, dictated_lines):
    """A dictated sentence written once at the cursor."""
    return script_editor.write_dictated_sentence(script_editor.start_dictated_sentence(), dictated_lines)


def test_dictated_lines_start_after_the_current_line_and_undo_as_one_step(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.SCENE, "La taverne")])
    _dictate(script_editor, [DictatedLine(Type.CHARACTER, "Joe"), DictatedLine(Type.DIALOG, "Salut les gars.")])
    assert script_editor.get_elements() == [
        ScriptElement(Type.SCENE, "La taverne"),
        ScriptElement(Type.CHARACTER, "Joe"),
        ScriptElement(Type.DIALOG, "Salut les gars."),
    ]
    qtbot.keySequence(script_editor, QKeySequence(QKeySequence.StandardKey.Undo))
    assert script_editor.get_elements() == [ScriptElement(Type.SCENE, "La taverne")]


def test_dictated_words_without_a_type_continue_the_current_line(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Salut.")])
    _dictate(script_editor, [DictatedLine(None, "Ça va ?")])
    assert script_editor.get_elements()[-1] == ScriptElement(Type.DIALOG, "Salut. Ça va ?")


def test_a_dictated_type_takes_an_empty_line_and_an_empty_script_starts_with_a_dialog(qtbot):
    script_editor = _build_editor(qtbot, [])
    _dictate(script_editor, [DictatedLine(None, "Hello guys")])
    assert script_editor.get_elements() == [ScriptElement(Type.DIALOG, "Hello guys")]
    _press(qtbot, script_editor, Qt.Key.Key_Return)  # an empty Character line
    _dictate(script_editor, [DictatedLine(Type.INDICATION, "Il rit")])
    assert _types(script_editor) == [Type.DIALOG, Type.INDICATION]


def test_a_dictated_sentence_is_rewritten_as_it_is_heard_and_undone_as_one_step(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Salut.")])
    dictated_sentence = script_editor.start_dictated_sentence()
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va")])  # a first piece
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va les")])  # with the next one
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va, les gars ?")])  # heard whole
    assert script_editor.get_elements()[-1] == ScriptElement(Type.DIALOG, "Salut. Ça va, les gars ?")
    assert script_editor.textCursor().atEnd()  # the cursor followed the sentence
    qtbot.keySequence(script_editor, QKeySequence(QKeySequence.StandardKey.Undo))
    assert script_editor.get_elements()[-1] == ScriptElement(Type.DIALOG, "Salut.")


def test_a_dictated_sentence_rewritten_into_lines_of_other_types(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.SCENE, "La taverne")])
    dictated_sentence = script_editor.start_dictated_sentence()
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Joe dit")])
    script_editor.write_dictated_sentence(
        dictated_sentence, [DictatedLine(Type.CHARACTER, "Joe"), DictatedLine(Type.DIALOG, "Salut.")]
    )
    assert script_editor.get_elements() == [
        ScriptElement(Type.SCENE, "La taverne"),
        ScriptElement(Type.CHARACTER, "Joe"),
        ScriptElement(Type.DIALOG, "Salut."),
    ]


def test_the_user_typing_elsewhere_keeps_their_cursor_and_their_own_undo_step(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Salut."), ScriptElement(Type.CHARACTER, "")])
    first_line_end = len("Salut.")
    dictated_sentence = script_editor.start_dictated_sentence(first_line_end)
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça")])
    script_editor.moveCursor(QTextCursor.MoveOperation.End)
    script_editor.insertPlainText("Léa")  # the user types the next character meanwhile
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va ?")])
    assert [element.text for element in script_editor.get_elements()] == ["Salut. Ça va ?", "Léa"]
    assert script_editor.textCursor().atEnd()  # still after "Léa"
    qtbot.keySequence(script_editor, QKeySequence(QKeySequence.StandardKey.Undo))  # undoes the sentence's rewrite
    assert [element.text for element in script_editor.get_elements()][1] == "Léa"


def test_a_dictated_sentence_the_user_changed_is_theirs(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Salut.")])
    dictated_sentence = script_editor.start_dictated_sentence()
    script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va")])
    text_cursor = script_editor.textCursor()
    text_cursor.setPosition(len("Salut. Ça"))
    text_cursor.insertText(" bien,")  # typed inside the sentence
    assert not script_editor.write_dictated_sentence(dictated_sentence, [DictatedLine(None, "Ça va, toi ?")])
    assert script_editor.get_elements() == [ScriptElement(Type.DIALOG, "Salut. Ça bien, va")]


def test_character_lines_propose_known_names(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Hi.")])
    script_editor.set_proposed_names(("Coquelicot", "Jerefa"), ("Cave",))
    script_editor.show()
    _press(qtbot, script_editor, Qt.Key.Key_Return)  # Dialog -> Character
    _type_line(qtbot, script_editor, "coq")
    assert script_editor.name_completer.completer.popup().isVisible()
    script_editor.name_completer.completer.activated[str].emit("Coquelicot")
    assert script_editor.get_elements()[-1:] == [ScriptElement(Type.CHARACTER, "Coquelicot")]
    assert read_line_state(script_editor.textCursor().block()).element_type == Type.DIALOG


def test_place_lines_propose_known_places_without_their_brackets(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.PLACE, "")])
    script_editor.set_proposed_names(("Ambre",), ("Ambiance taverne", "Cave"))
    script_editor.show()
    _type_line(qtbot, script_editor, "[amb")
    popup_model = script_editor.name_completer.completer.completionModel()
    assert script_editor.name_completer.is_shown()
    assert [popup_model.index(row, 0).data() for row in range(popup_model.rowCount())] == ["Ambiance taverne"]
    script_editor.name_completer.completer.activated[str].emit("Ambiance taverne")
    assert script_editor.get_elements()[0] == ScriptElement(Type.PLACE, "Ambiance taverne")


def test_a_known_place_or_a_dialog_proposes_nothing(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.PLACE, "")])
    script_editor.set_proposed_names(("Cassandre",), ("Cave",))
    script_editor.show()
    _type_line(qtbot, script_editor, "Cave")
    assert not script_editor.name_completer.is_shown()
    dialog_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "")])
    dialog_editor.set_proposed_names(("Cassandre",), ("Cave",))
    dialog_editor.show()
    _type_line(qtbot, dialog_editor, "Ca")
    assert not dialog_editor.name_completer.is_shown()


def test_layout_change_moves_the_lines_but_keeps_the_elements(qtbot):
    script_elements = [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Hi.")]
    script_editor = _build_editor(qtbot, script_elements)
    us_character_indent = script_editor.document().firstBlock().blockFormat().leftMargin()
    script_editor.set_page_layout(BBC_RADIO_LAYOUT)
    assert script_editor.document().firstBlock().blockFormat().leftMargin() < us_character_indent
    assert script_editor.get_elements() == script_elements
    assert BBC_RADIO_LAYOUT.tags[Type.SOUND_DESIGN] == "F/X" and US_PODCAST_LAYOUT.tags[Type.SOUND_DESIGN] == "SFX"


# ----- The user's formatting -----------------------------------------------------

BOLD_RED = TextFormat(is_bold=True, text_color="#ff0000")


def _select(script_editor: ScriptEditor, element_index: int, start: int, end: int) -> None:
    block = script_editor.list_element_blocks()[element_index]
    selection_cursor = QTextCursor(block)
    selection_cursor.setPosition(block.position() + start)
    selection_cursor.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
    script_editor.setTextCursor(selection_cursor)


def _shown_format_at(script_editor: ScriptEditor, element_index: int, position: int) -> TextFormat:
    _select(script_editor, element_index, position, position + 1)
    return script_editor.get_shown_format_at_cursor()


def test_formatted_letters_become_a_format_run_and_are_drawn(qtbot):
    script_editor = _build_editor(
        qtbot, [ScriptElement(Type.CHARACTER, "Joe"), ScriptElement(Type.DIALOG, "Anyone here?")]
    )
    _select(script_editor, 1, 0, 6)

    script_editor.apply_user_format(BOLD_RED)

    assert script_editor.get_elements()[1].format_runs == (FormatRun(0, 6, BOLD_RED),)
    assert script_editor.get_selection_place() == (1, Type.DIALOG, False)
    shown_format = _shown_format_at(script_editor, 1, 2)
    assert shown_format.is_bold and shown_format.text_color == "#ff0000"
    assert not _shown_format_at(script_editor, 1, 8).is_bold
    script_editor.undo()
    assert script_editor.get_elements()[1].format_runs == ()


def test_format_runs_are_loaded_and_cleared(qtbot):
    script_editor = _build_editor(
        qtbot, [ScriptElement(Type.DIALOG, "Anyone here?", format_runs=(FormatRun(7, 11, BOLD_RED),))]
    )
    assert script_editor.get_elements()[0].format_runs == (FormatRun(7, 11, BOLD_RED),)

    _select(script_editor, 0, 0, 12)
    assert script_editor.get_selection_place() == (0, Type.DIALOG, True)
    script_editor.clear_user_format()

    assert script_editor.get_elements()[0].format_runs == ()


def test_names_and_setup_cues_get_their_format(qtbot):
    script_editor = _build_editor(
        qtbot,
        [
            ScriptElement(Type.CHARACTER, "Joe + Lala"),
            ScriptElement(Type.DIALOG, "Hi."),
            ScriptElement(Type.CHARACTER, "Lala VO"),
        ],
    )

    script_editor.set_name_formats({"lala": TextFormat(is_italic=True)}, {"lala vo": TextFormat(text_color="#0000ff")})

    assert _shown_format_at(script_editor, 0, 6).is_italic and not _shown_format_at(script_editor, 0, 0).is_italic
    assert _shown_format_at(script_editor, 2, 5).text_color == "#0000ff"  # the whole setup cue
    assert _shown_format_at(script_editor, 2, 0).is_italic  # and the name in it


def test_cmd_b_asks_the_owner_to_switch_bold(qtbot):
    script_editor = _build_editor(qtbot, [ScriptElement(Type.DIALOG, "Anyone here?")])
    _select(script_editor, 0, 0, 6)

    with qtbot.waitSignal(script_editor.text_format_requested) as format_signal:
        qtbot.keyClick(script_editor, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)

    assert format_signal.args == [TextFormat(is_bold=True)]


def _block_position(script_editor: ScriptEditor, element_index: int):
    """A point inside an element's line, in the viewport."""
    cursor = QTextCursor(script_editor.document().findBlockByNumber(element_index))
    return script_editor.cursorRect(cursor).center()


def test_the_right_click_menu_is_about_the_line_under_the_mouse_even_with_another_line_selected(qtbot, monkeypatch):
    monkeypatch.setattr(script_editor_module, "show_menu", lambda _menu, _position: None)
    script_editor = _build_editor(
        qtbot,
        [ScriptElement(Type.CHARACTER, "JOE"), ScriptElement(Type.DIALOG, "Hi."), ScriptElement(Type.DIALOG, "Bye.")],
    )
    script_editor.resize(600, 400)
    script_editor.show()
    clicked_elements = []
    script_editor.set_context_menu_extender(
        lambda _menu, element_index, _position: clicked_elements.append(element_index)
    )
    selection = QTextCursor(script_editor.document().findBlockByNumber(0))
    selection.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
    script_editor.setTextCursor(selection)  # "JOE" selected

    script_editor._show_context_menu(_block_position(script_editor, 2))  # right-click on "Bye."
    assert clicked_elements == [2] and not script_editor.textCursor().hasSelection()  # the cursor went there

    script_editor.setTextCursor(selection)
    script_editor._show_context_menu(_block_position(script_editor, 0))  # inside the selection
    assert clicked_elements == [2, 0] and script_editor.textCursor().hasSelection()  # the selection stays
