"""Settings ▸ Dictate: the cues typed or recorded, the language, the pieces' length, the names' choice, the AI check
(the cues' rules are test_dictation_cues', the listener's test_phrase_listener's)."""

import pytest

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.application import dictation_settings_page as page_module
from easy_saga.ui.application.dictation_settings_page import DictationSettingsPage
from easy_saga.ui.common.dictation_settings import (
    is_ai_check_enabled,
    read_dictation_cues,
    read_dictation_language,
    read_piece_seconds,
)
from dictation_fakes import WHOLE_PHRASE, install_fake_speech, say


@pytest.fixture
def fake_speech(monkeypatch):
    monkeypatch.setattr(page_module, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(page_module, "is_language_model_downloaded", lambda: True)
    return install_fake_speech(monkeypatch)


def _build_page(qtbot) -> DictationSettingsPage:
    page = DictationSettingsPage()
    qtbot.addWidget(page)
    page.show()
    return page


def _choose_row(page: DictationSettingsPage, element_type: ScriptElementType | None) -> None:
    page.cue_table.choose_row_by_key(element_type.value if element_type else "speaker")


def _cue_cell(page: DictationSettingsPage, element_type: ScriptElementType | None) -> str:
    return next(", ".join(row.cues) for row in page.cue_table.rows if row.element_type == element_type)


def test_each_dictated_line_type_and_the_dialog_after_a_name_are_listed(qtbot, fake_speech):
    page = _build_page(qtbot)
    assert [row.element_type for row in page.cue_table.rows][:3] == [
        ScriptElementType.SCENE,
        ScriptElementType.CHARACTER,
        ScriptElementType.DIALOG,
    ]
    assert page.cue_table.rows[-1].element_type is None
    assert _cue_cell(page, ScriptElementType.CHARACTER) == "type character, type personnage"
    assert _cue_cell(page, None) == "says, dit"


def test_a_cue_typed_replaces_the_rows_cues_and_is_saved(qtbot, fake_speech):
    page = _build_page(qtbot)
    character_row = page.cue_table.rows[1]
    page._on_cues_typed(character_row, "perso, type character")
    assert read_dictation_cues().list_cues(ScriptElementType.CHARACTER) == ("perso", "type character")
    assert _cue_cell(page, ScriptElementType.CHARACTER) == "perso, type character"
    _choose_row(page, ScriptElementType.CHARACTER)
    page.restore_button.click()
    assert read_dictation_cues().list_cues(ScriptElementType.CHARACTER) == ("type character", "type personnage")


def test_a_recorded_cue_adds_the_words_heard(qtbot, fake_speech):
    page = _build_page(qtbot)
    _choose_row(page, ScriptElementType.CHARACTER)
    page.record_button.click()
    assert page.record_button.text() == "Stop"
    fake_speech.heard_texts.append("Perso.")
    say(page._cue_recorder, WHOLE_PHRASE)
    qtbot.waitUntil(lambda: "perso" in read_dictation_cues().list_cues(ScriptElementType.CHARACTER))
    assert read_dictation_cues().list_cues(ScriptElementType.CHARACTER)[-1] == "perso"
    assert "“perso”" in page.recording_label.text()
    assert page.record_button.text() == "Record a cue"
    assert not page._cue_recorder.is_on()


def test_stopping_a_recording_with_nothing_said(qtbot, fake_speech):
    page = _build_page(qtbot)
    _choose_row(page, ScriptElementType.NOTE)
    page.record_button.click()
    page.record_button.click()
    assert page.recording_label.text() == "Nothing heard."
    assert page.record_button.text() == "Record a cue"


def test_the_choices_are_saved(qtbot, fake_speech):
    page = _build_page(qtbot)
    page.language_combo.setCurrentIndex(2)
    page.language_combo.activated.emit(2)
    assert read_dictation_language() == "en"
    page.piece_spin_box.setValue(3.5)
    assert read_piece_seconds() == 3.5
    page.speaker_names_combo.setCurrentIndex(1)
    page.speaker_names_combo.activated.emit(1)
    assert read_dictation_cues().is_any_name_speaker
    page.ai_check_box.setChecked(False)
    assert not is_ai_check_enabled()


def test_without_the_models_links_ask_for_them(qtbot, fake_speech, monkeypatch):
    monkeypatch.setattr(page_module, "is_speech_model_downloaded", lambda: False)
    monkeypatch.setattr(page_module, "is_language_model_downloaded", lambda: False)
    page = _build_page(qtbot)
    _choose_row(page, ScriptElementType.CHARACTER)
    assert not page.record_button.isEnabled()
    assert "Tools ▸ Rush analysis" in page.model_links_label.text()
    assert "Tools ▸ AI analysis" in page.model_links_label.text()
    with qtbot.waitSignal(page.ai_settings_requested):
        page.model_links_label.linkActivated.emit("ai")
    with qtbot.waitSignal(page.speech_settings_requested):
        page.model_links_label.linkActivated.emit("speech")
