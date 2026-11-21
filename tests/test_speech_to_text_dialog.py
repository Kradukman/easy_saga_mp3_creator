"""Tools > Speech to text…: the two models, their download, and which one transcribes the rushes."""

from PySide6.QtCore import QSettings

from easy_saga.ml.model_files import ENGLISH_SPEECH, MULTILINGUAL_SPEECH
from easy_saga.ui.application import speech_to_text_dialog as dialog_module
from easy_saga.ui.application.speech_to_text_dialog import SpeechToTextDialog
from easy_saga.ui.common import speech_model_download
from easy_saga.ui.common.ai_models import SPEECH_MODEL_SETTING, get_chosen_speech_model


def _build_dialog(qtbot, monkeypatch, downloaded_names):
    """A dialog where the models named in `downloaded_names` (a set, may grow) are downloaded."""
    monkeypatch.setattr(dialog_module, "is_model_downloaded", lambda spec, _folder: spec.name in downloaded_names)
    monkeypatch.setattr(
        speech_model_download,
        "is_speech_model_downloaded",
        lambda: get_chosen_speech_model().spec.name in downloaded_names,
    )
    QSettings().remove(SPEECH_MODEL_SETTING)
    dialog = SpeechToTextDialog()
    qtbot.addWidget(dialog)
    return dialog


def test_both_models_are_listed_with_their_state_and_multilingual_is_chosen(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, {MULTILINGUAL_SPEECH.spec.name})
    multilingual_row = dialog.model_rows[MULTILINGUAL_SPEECH.key]
    english_row = dialog.model_rows[ENGLISH_SPEECH.key]

    assert multilingual_row.choice_button.isChecked()
    assert "large-v3-turbo" in multilingual_row.choice_button.text()
    assert "French" in multilingual_row.details_label.text()
    assert multilingual_row.state_label.text() == "downloaded"
    assert multilingual_row.action_button.isHidden()
    assert "English" in english_row.choice_button.text()
    assert english_row.state_label.text() == "not downloaded"
    assert not english_row.action_button.isHidden()
    assert english_row.action_button.text() == "Download"


def test_choosing_a_downloaded_model_saves_it_and_says_it_is_ready(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, {ENGLISH_SPEECH.spec.name})

    with qtbot.waitSignal(dialog.speech_model_ready):
        dialog.model_rows[ENGLISH_SPEECH.key].choice_button.click()

    assert get_chosen_speech_model() == ENGLISH_SPEECH


def test_a_finished_download_of_the_chosen_model_says_it_is_ready(qtbot, monkeypatch):
    downloaded_names = set()
    dialog = _build_dialog(qtbot, monkeypatch, downloaded_names)
    monkeypatch.setattr(speech_model_download, "download_model", lambda spec, *args: downloaded_names.add(spec.name))
    multilingual_row = dialog.model_rows[MULTILINGUAL_SPEECH.key]

    with qtbot.waitSignal(dialog.speech_model_ready, timeout=5000):
        multilingual_row.action_button.click()

    assert multilingual_row.state_label.text() == "downloaded"
    assert multilingual_row.action_button.isHidden()
