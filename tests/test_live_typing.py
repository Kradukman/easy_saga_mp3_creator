"""Dictation in the Script tab (Livetyping and one line), with a fake microphone and a fake speech model.

The rules are tested where they live: the cues in test_dictation_commands, the corrections in
test_dictation_correction, the listener in test_phrase_listener, the sentence's rewriting in test_script_editor.
Here: the wiring, the user's examples, what is shown.
"""

from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QTextCursor

from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.episode.script.editing.dictation_cues import build_default_dictation_cues
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.dictation_settings import save_dictation_cues, save_dictation_language
from easy_saga.ui.episode.script import script_dictation as script_dictation_module
from easy_saga.ui.episode.script.script_tab import ScriptTab
from dictation_fakes import LAST_PIECE, PIECE, WHOLE_PHRASE, FakeMicrophone, install_fake_speech, say
from script_tab_fixtures import _open_edit_script


@pytest.fixture
def fake_speech(monkeypatch):
    monkeypatch.setattr(script_dictation_module, "is_language_model_downloaded", lambda: False)
    return install_fake_speech(monkeypatch)


def _open_editor(qtbot, tmp_path) -> ScriptTab:
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.show()
    script_tab.views.on_editor_edit_requested()
    script_tab.script_editor.moveCursor(QTextCursor.MoveOperation.End)
    return script_tab


def _listener(script_tab: ScriptTab):
    return script_tab.dictation._listener


def _last_lines(script_tab: ScriptTab, count: int) -> list[tuple[ScriptElementType, str]]:
    return [(element.element_type, element.text) for element in script_tab.script_editor.get_elements()[-count:]]


def test_livetyping_is_off_by_default_and_shown_only_while_editing(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    live_typing = script_tab.live_typing
    assert live_typing.isVisible()
    assert not live_typing.toggle_button.isChecked()
    assert live_typing.toggle_button.shortcut() == QKeySequence("Ctrl+Shift+D")
    live_typing.toggle_button.setChecked(True)
    assert live_typing.is_on()
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)  # the read view
    assert not live_typing.isVisible()
    assert not script_tab.dictation.is_on()


def test_a_sentence_is_written_while_said_then_heard_again_one_undo(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    line_count = len(script_editor.get_elements())
    block_count = script_editor.document().blockCount()
    script_tab.live_typing.toggle_button.setChecked(True)
    fake_speech.heard_texts += ["Type personnage", "Type personnage Neli. Type dialogue Salut les gars."]
    say(_listener(script_tab), PIECE)
    qtbot.waitUntil(lambda: script_editor.document().blockCount() == block_count + 1)  # the piece: a Character line
    say(_listener(script_tab), LAST_PIECE)
    qtbot.waitUntil(lambda: len(script_editor.get_elements()) == line_count + 2)
    assert _last_lines(script_tab, 2) == [
        (ScriptElementType.CHARACTER, "NELI"),  # the script's spelling
        (ScriptElementType.DIALOG, "Salut les gars."),
    ]
    assert fake_speech.calls[0][1] == "fr"  # the script's dialogs are French
    assert "NELI" in fake_speech.calls[0][2]  # the characters' names, for the speech model
    script_editor.undo()
    assert len(script_editor.get_elements()) == line_count


def test_the_users_cues_and_a_name_with_says(qtbot, tmp_path, fake_speech):
    default_cues = build_default_dictation_cues()
    french_cues = default_cues.get_language_cues(FRENCH)
    users_french = replace(
        french_cues, cues_by_type={**french_cues.cues_by_type, ScriptElementType.CHARACTER: ("perso",)}
    )
    save_dictation_cues(replace(default_cues, cues_by_language={**default_cues.cues_by_language, FRENCH: users_french}))
    script_tab = _open_editor(qtbot, tmp_path)
    script_tab.live_typing.toggle_button.setChecked(True)
    fake_speech.heard_texts += ["Perso Kergan.", "Neli dit on y va !"]
    say(_listener(script_tab), WHOLE_PHRASE)
    say(_listener(script_tab), WHOLE_PHRASE)
    qtbot.waitUntil(lambda: _last_lines(script_tab, 1) == [(ScriptElementType.DIALOG, "On y va !")])
    assert _last_lines(script_tab, 3) == [
        (ScriptElementType.CHARACTER, "KERGAN"),
        (ScriptElementType.CHARACTER, "NELI"),
        (ScriptElementType.DIALOG, "On y va !"),
    ]


def test_in_english_a_french_cue_is_only_words(qtbot, tmp_path, fake_speech):
    save_dictation_language(ENGLISH)
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    line_count = len(script_editor.get_elements())
    script_tab.live_typing.toggle_button.setChecked(True)
    fake_speech.heard_texts += ["Type personnage Kergan. Type character Neli."]
    say(_listener(script_tab), WHOLE_PHRASE)
    qtbot.waitUntil(lambda: _last_lines(script_tab, 1) == [(ScriptElementType.CHARACTER, "NELI")])
    assert fake_speech.calls[0][1] == ENGLISH
    assert len(script_editor.get_elements()) == line_count + 1  # only "type character" started a line
    assert "Type personnage" in script_editor.toPlainText()  # written as words


def test_the_users_example_type_the_character_dictate_only_the_dialog(qtbot, tmp_path, fake_speech):
    """ "J" → Joe, Return → a Dialog line, Cmd+D, the words said, Cmd+D again: only the dialog is dictated."""
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    qtbot.keyClick(script_editor, Qt.Key.Key_Return)  # after "Ok.": a Character line
    qtbot.keyClicks(script_editor, "Neli")
    qtbot.keyClick(script_editor, Qt.Key.Key_Return)  # a Dialog line
    script_tab.line_dictation.toggle_action.trigger()  # Cmd+D (its shortcut: test_line_dictation_shortcut…)
    assert script_tab.dictation.get_dictated_block_number() == script_editor.textCursor().blockNumber()
    assert "Dictating the line" in script_tab.live_typing.status_label.text()
    fake_speech.heard_texts += ["Hi bastards, happy to see me again?", "I bet", "I bet you are!"]
    say(_listener(script_tab), WHOLE_PHRASE)
    say(_listener(script_tab), PIECE)  # the next sentence, still being said
    qtbot.waitUntil(lambda: _last_lines(script_tab, 1)[0][1].endswith("again? I bet"))
    script_tab.line_dictation.toggle_action.trigger()  # stop: the sentence is heard whole and still written
    assert not script_tab.dictation.is_on()
    qtbot.waitUntil(lambda: _last_lines(script_tab, 1)[0][1].endswith("I bet you are!"))
    assert _last_lines(script_tab, 2) == [
        (ScriptElementType.CHARACTER, "Neli"),
        (ScriptElementType.DIALOG, "Hi bastards, happy to see me again? I bet you are!"),
    ]
    script_editor.undo()  # one sentence
    assert _last_lines(script_tab, 1) == [(ScriptElementType.DIALOG, "Hi bastards, happy to see me again?")]


def test_line_dictation_shortcut_is_cmd_d_in_the_editor(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    toggle_action = script_tab.line_dictation.toggle_action
    assert toggle_action.shortcut() == QKeySequence("Ctrl+D")  # Cmd+D on macOS
    assert toggle_action in script_tab.script_editor.actions()


def test_a_line_is_dictated_only_in_a_dialog_or_an_indication(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    qtbot.keyClick(script_editor, Qt.Key.Key_Return)  # a Character line
    assert not script_tab.line_dictation.menu_action.isVisible()
    script_tab.line_dictation.toggle_action.trigger()
    assert not script_tab.dictation.is_on()
    assert "dialog or an indication" in script_tab.live_typing.status_label.text()
    qtbot.keyClicks(script_editor, "Neli")
    qtbot.keyClick(script_editor, Qt.Key.Key_Return)
    assert script_tab.line_dictation.menu_action.isVisible()
    assert script_tab.line_dictation.menu_action.text() == "🎤 Dictate this line"


def test_the_gutter_mark_starts_and_stops_and_leaving_the_line_stops(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    gutter = script_editor.gutter
    gutter.dictation_clicked.emit()  # the cursor is on "Ok.", a dialog
    assert script_tab.dictation.get_dictated_block_number() == script_editor.textCursor().blockNumber()
    assert gutter._dictated_block_number == script_editor.textCursor().blockNumber()
    assert script_tab.line_dictation.menu_action.text() == "⏹ Stop dictating"
    gutter.dictation_clicked.emit()
    assert not script_tab.dictation.is_on()
    assert gutter._dictated_block_number is None
    gutter.dictation_clicked.emit()
    script_editor.moveCursor(QTextCursor.MoveOperation.Start)  # another line
    assert not script_tab.dictation.is_on()


def test_a_sentence_still_being_heard_lands_in_its_line(qtbot, tmp_path, fake_speech):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    script_tab.line_dictation.toggle_action.trigger()  # on "Ok."
    fake_speech.heard_texts += ["Bien reçu."]
    say(_listener(script_tab), WHOLE_PHRASE)
    qtbot.keyClick(script_editor, Qt.Key.Key_Return)  # the user goes on typing at once
    qtbot.keyClicks(script_editor, "Neli")
    qtbot.waitUntil(lambda: not _listener(script_tab).is_busy())
    assert _last_lines(script_tab, 2) == [
        (ScriptElementType.DIALOG, "Ok. Bien reçu."),
        (ScriptElementType.CHARACTER, "Neli"),
    ]


def test_without_the_model_a_link_asks_for_it(qtbot, tmp_path, fake_speech, monkeypatch):
    monkeypatch.setattr("easy_saga.ui.common.phrase_listener.is_speech_model_downloaded", lambda: False)
    script_tab = _open_editor(qtbot, tmp_path)
    live_typing = script_tab.live_typing
    live_typing.toggle_button.setChecked(True)
    assert not live_typing.toggle_button.isChecked()
    assert "Tools ▸ Rush analysis" in live_typing.status_label.text()
    with qtbot.waitSignal(script_tab.speech_settings_requested):
        live_typing.status_label.linkActivated.emit("speech")


def test_no_microphone_is_said(qtbot, tmp_path, fake_speech):
    FakeMicrophone.is_present = False
    script_tab = _open_editor(qtbot, tmp_path)
    script_tab.live_typing.toggle_button.setChecked(True)
    assert not script_tab.live_typing.toggle_button.isChecked()
    assert script_tab.live_typing.status_label.text() == "No microphone found."


def test_the_ai_model_corrects_only_a_doubtful_word(qtbot, tmp_path, fake_speech, monkeypatch):
    class FakeLanguageModel:
        def answer(self, _system_message, sentence, _largest_token_count):
            return sentence.replace("bastringe", "bastringue").replace("Ok", "Okay")

    fake_models = type("FakeModels", (), {"label_reranker": type("Reranker", (), {"model": FakeLanguageModel()})()})
    monkeypatch.setattr(script_dictation_module, "is_language_model_downloaded", lambda: True)
    monkeypatch.setattr(script_dictation_module, "get_shared_ai_models", lambda: fake_models)
    script_tab = _open_editor(qtbot, tmp_path)
    script_tab.line_dictation.toggle_action.trigger()
    fake_speech.heard_texts += ["Ok, quel bastringe."]
    say(_listener(script_tab), WHOLE_PHRASE)
    qtbot.waitUntil(lambda: "Corrected" in script_tab.live_typing.status_label.text())
    assert _last_lines(script_tab, 1) == [(ScriptElementType.DIALOG, "Ok. Ok, quel bastringue.")]
