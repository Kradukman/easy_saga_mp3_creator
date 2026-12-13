"""Livetyping in the Script tab, with a fake microphone and a fake speech model.

The phrase rules are tested in test_dictation_commands and test_phrase_detection, the editor's writing in
test_script_editor.
"""

import numpy
import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeySequence

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script import live_typing as live_typing_module
from easy_saga.ui.episode.script.script_tab import ScriptTab
from script_tab_fixtures import _open_edit_script


class _FakeMicrophone(QObject):
    samples_heard = Signal(object)
    is_present = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_recording = False

    def start(self):
        self._is_recording = _FakeMicrophone.is_present
        return self._is_recording

    def stop(self):
        self._is_recording = False

    def is_recording(self):
        return self._is_recording


class _OnePhrasePerPiece:
    """Each piece of sound heard is a whole phrase (the real cutting is test_phrase_detection's)."""

    def add_samples(self, new_samples):
        return [new_samples]


class _FakeTranscriber:
    def __init__(self):
        self.phrase_texts = []
        self.languages = []

    def transcribe_phrase(self, _speech_samples, language, _prompt):
        self.languages.append(language)
        return self.phrase_texts.pop(0)


@pytest.fixture
def fake_transcriber(monkeypatch):
    transcriber = _FakeTranscriber()
    _FakeMicrophone.is_present = True
    monkeypatch.setattr(live_typing_module, "MicrophoneCapture", _FakeMicrophone)
    monkeypatch.setattr(live_typing_module, "PhraseDetector", _OnePhrasePerPiece)
    monkeypatch.setattr(live_typing_module, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(live_typing_module, "get_shared_speech_transcriber", lambda: transcriber)
    return transcriber


def _open_editor(qtbot, tmp_path) -> ScriptTab:
    script_tab = _open_edit_script(qtbot, tmp_path)
    script_tab.show()
    script_tab.views.on_editor_edit_requested()
    return script_tab


def _say(live_typing, phrase_text: str, transcriber: _FakeTranscriber) -> None:
    transcriber.phrase_texts.append(phrase_text)
    live_typing._microphone.samples_heard.emit(numpy.full(1600, 0.1, dtype=numpy.float32))


def test_livetyping_is_off_by_default_and_shown_only_while_editing(qtbot, tmp_path, fake_transcriber):
    script_tab = _open_editor(qtbot, tmp_path)
    live_typing = script_tab.live_typing
    assert live_typing.isVisible()
    assert not live_typing.toggle_button.isChecked()
    assert live_typing.toggle_button.shortcut() == QKeySequence("Ctrl+Shift+D")
    live_typing.toggle_button.setChecked(True)
    assert live_typing.is_on()
    qtbot.keyClick(script_tab.script_editor, Qt.Key.Key_Escape)  # the read view
    assert not live_typing.isVisible()
    assert not live_typing.is_on()


def test_dictated_phrases_are_written_in_order_one_undo_each(qtbot, tmp_path, fake_transcriber):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    script_editor.moveCursor(script_editor.textCursor().MoveOperation.End)
    line_count = len(script_editor.get_elements())
    script_tab.live_typing.toggle_button.setChecked(True)
    _say(script_tab.live_typing, "Type Personnage Joe.", fake_transcriber)
    _say(script_tab.live_typing, "Type dialogue Salut les gars.", fake_transcriber)
    qtbot.waitUntil(lambda: len(script_editor.get_elements()) == line_count + 2)
    new_lines = [(element.element_type, element.text) for element in script_editor.get_elements()[-2:]]
    assert new_lines == [(ScriptElementType.CHARACTER, "Joe"), (ScriptElementType.DIALOG, "Salut les gars.")]
    assert fake_transcriber.languages == ["fr", "fr"]  # the script's dialogs are French
    script_editor.undo()
    assert len(script_editor.get_elements()) == line_count + 1


def test_a_phrase_heard_after_switching_off_is_not_written(qtbot, tmp_path, fake_transcriber):
    script_tab = _open_editor(qtbot, tmp_path)
    script_editor = script_tab.script_editor
    elements_before = script_editor.get_elements()
    live_typing = script_tab.live_typing
    live_typing.toggle_button.setChecked(True)
    _say(live_typing, "Type note trop tard", fake_transcriber)
    live_typing.toggle_button.setChecked(False)
    qtbot.waitUntil(lambda: not live_typing._is_transcribing)
    assert script_editor.get_elements() == elements_before


def test_without_the_model_a_link_asks_for_it(qtbot, tmp_path, fake_transcriber, monkeypatch):
    monkeypatch.setattr(live_typing_module, "is_speech_model_downloaded", lambda: False)
    script_tab = _open_editor(qtbot, tmp_path)
    live_typing = script_tab.live_typing
    live_typing.toggle_button.setChecked(True)
    assert not live_typing.toggle_button.isChecked()
    assert "Tools ▸ Rush analysis" in live_typing.status_label.text()
    with qtbot.waitSignal(script_tab.speech_settings_requested):
        live_typing.status_label.linkActivated.emit("speech")


def test_a_silent_microphone_switches_livetyping_off_saying_why(qtbot, tmp_path, fake_transcriber):
    script_tab = _open_editor(qtbot, tmp_path)
    live_typing = script_tab.live_typing
    live_typing.toggle_button.setChecked(True)
    for _piece in range(31):  # 3.1 s of zeros
        live_typing._microphone.samples_heard.emit(numpy.zeros(1600, dtype=numpy.float32))
    assert not live_typing.is_on()
    assert "microphone" in live_typing.status_label.text()


def test_no_microphone_is_said(qtbot, tmp_path, fake_transcriber):
    _FakeMicrophone.is_present = False
    script_tab = _open_editor(qtbot, tmp_path)
    script_tab.live_typing.toggle_button.setChecked(True)
    assert not script_tab.live_typing.toggle_button.isChecked()
    assert script_tab.live_typing.status_label.text() == "No microphone found."
