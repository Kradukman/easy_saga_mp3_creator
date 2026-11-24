"""Tools > Rush analysis…: the speech models, their download, which one is used, and the resources to use."""

from PySide6.QtCore import QSettings

from easy_saga.ml.model_files import CAMPPLUS_VOICES, ENGLISH_SPEECH, ERES2NET_VOICES, LIGHT_SPEECH, MULTILINGUAL_SPEECH
from easy_saga.ui.application import rush_analysis_dialog as dialog_module
from easy_saga.ui.application.rush_analysis_dialog import RushAnalysisDialog
from easy_saga.ui.common import speech_model_download
from easy_saga.ui.common.ai_models import (
    SPEECH_MODEL_SETTING,
    MeasuredSpeed,
    count_processor_cores,
    get_chosen_speech_model,
    get_chosen_voice_model,
    get_cpu_thread_count,
    get_matching_settings,
    is_automatic_analysis_enabled,
    record_model_speed,
)


def _build_dialog(qtbot, monkeypatch, downloaded_names):
    """A dialog where the models named in `downloaded_names` (a set, may grow) are downloaded."""
    monkeypatch.setattr(dialog_module, "is_model_downloaded", lambda spec, _folder: spec.name in downloaded_names)
    monkeypatch.setattr(
        speech_model_download,
        "is_speech_model_downloaded",
        lambda: get_chosen_speech_model().spec.name in downloaded_names,
    )
    QSettings().remove(SPEECH_MODEL_SETTING)
    dialog = RushAnalysisDialog()
    qtbot.addWidget(dialog)
    return dialog


def test_the_models_are_listed_with_their_state_and_multilingual_is_chosen(qtbot, monkeypatch):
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
    assert list(dialog.model_rows)[:3] == [LIGHT_SPEECH.key, MULTILINGUAL_SPEECH.key, ENGLISH_SPEECH.key]
    assert "Whisper small" in dialog.model_rows[LIGHT_SPEECH.key].choice_button.text()


def test_choosing_a_downloaded_model_saves_it_and_says_it_is_ready(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, {ENGLISH_SPEECH.spec.name})

    with qtbot.waitSignal(dialog.waiting_rushes_can_start):
        dialog.model_rows[ENGLISH_SPEECH.key].choice_button.click()

    assert get_chosen_speech_model() == ENGLISH_SPEECH


def test_a_finished_download_of_the_chosen_model_says_it_is_ready(qtbot, monkeypatch):
    downloaded_names = set()
    dialog = _build_dialog(qtbot, monkeypatch, downloaded_names)
    monkeypatch.setattr(speech_model_download, "download_model", lambda spec, *args: downloaded_names.add(spec.name))
    multilingual_row = dialog.model_rows[MULTILINGUAL_SPEECH.key]

    with qtbot.waitSignal(dialog.waiting_rushes_can_start, timeout=5000):
        multilingual_row.action_button.click()

    assert multilingual_row.state_label.text() == "downloaded"
    assert multilingual_row.action_button.isHidden()


def test_the_cores_and_the_automatic_analysis_are_set_for_this_computer(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, set())
    resources_box = dialog.resources_box
    core_count = count_processor_cores()

    assert get_cpu_thread_count() == max(1, core_count // 2)  # half the cores by default
    assert resources_box.cores_slider.value() == get_cpu_thread_count()
    assert resources_box.cores_label.text() == f"Processor cores to use: {get_cpu_thread_count()} of {core_count}"
    resources_box.cores_slider.setValue(1)
    assert get_cpu_thread_count() == 1
    assert resources_box.cores_label.text() == f"Processor cores to use: 1 of {core_count}"

    assert not resources_box.automatic_checkbox.isChecked()  # off by default: rushes wait for Analyse
    assert resources_box.automatic_checkbox.text() == "Analyse new rushes automatically"
    with qtbot.assertNotEmitted(dialog.waiting_rushes_can_start):  # only new rushes are concerned
        resources_box.automatic_checkbox.click()
    assert is_automatic_analysis_enabled()


def test_the_dialog_matching_is_set_for_this_computer_and_links_the_rushes_again(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, set())
    matching_box = dialog.matching_box
    assert matching_box.pause_spin_box.value() == 15.0
    assert matching_box.said_alike_spin_box.value() == 87

    with qtbot.waitSignal(dialog.matching_settings_changed):
        matching_box.pause_spin_box.setValue(30.0)
    with qtbot.waitSignal(dialog.matching_settings_changed):
        matching_box.said_alike_spin_box.setValue(92)

    assert get_matching_settings().partial_take_largest_pause_seconds == 30.0
    assert get_matching_settings().said_alike_letter_similarity == 0.92


def test_each_model_shows_the_speed_it_reached_on_this_computer(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, set())
    light_row = dialog.model_rows[LIGHT_SPEECH.key]
    assert "On this computer" not in light_row.details_label.text()  # never used here

    record_model_speed(LIGHT_SPEECH.key, MeasuredSpeed(audio_seconds=600, elapsed_seconds=40))
    dialog.show_measured_speeds()

    assert light_row.details_label.text().endswith("On this computer, last rush: 10 min of audio in 40 s")
    assert "On this computer" not in dialog.model_rows[ENGLISH_SPEECH.key].details_label.text()


def test_the_voice_models_have_their_own_section_and_choice(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, monkeypatch, {ERES2NET_VOICES.spec.name})
    campplus_row = dialog.model_rows[CAMPPLUS_VOICES.key]
    eres2net_row = dialog.model_rows[ERES2NET_VOICES.key]

    assert dialog.voices_box.title() == "Voices"
    assert campplus_row.choice_button.isChecked()  # the default
    assert dialog.model_rows[MULTILINGUAL_SPEECH.key].choice_button.isChecked()  # a choice per task
    assert "CAM++ (28 MB)" in campplus_row.choice_button.text()
    assert campplus_row.action_button.text() == "Download"

    with qtbot.waitSignal(dialog.waiting_rushes_can_start):  # downloaded already: ready
        eres2net_row.choice_button.click()

    assert get_chosen_voice_model() == ERES2NET_VOICES
    assert get_chosen_speech_model() == MULTILINGUAL_SPEECH
    assert dialog.model_rows[MULTILINGUAL_SPEECH.key].choice_button.isChecked()
