"""The Rushes tab: several rushes, one block each (waveform, information, controller), added by drop or dialog."""

import threading
import time
from dataclasses import replace

import numpy
import pytest
import soundfile
from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QApplication, QFileDialog, QLineEdit, QMessageBox, QPushButton

from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain, with_gain_added
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.ui.episode.rushes.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.rushes.rush_transcript_view import DIALOG_COLUMN, KIND_COLUMN, TEXT_COLUMN, VOICE_COLUMN
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript
from easy_saga.ml.speech_transcriber import TranscriptionCancelledError
from easy_saga.ui.common import speech_model_download
from easy_saga.ui.common.ai_models import (
    get_chosen_speech_model,
    get_model_speed,
    is_automatic_analysis_enabled,
    is_automatic_completeness_enabled,
    set_automatic_analysis_enabled,
)
from easy_saga.ui.episode.rushes import rush_transcription, rush_voices, rushes_voices
from easy_saga.ui.episode.rushes import rush_voices_panel
from easy_saga.ui.episode.rushes.rush_transcript_panel import (
    DONE,
    NOT_STARTED,
    MODEL_NEEDED,
    STOPPED,
    TRANSCRIBING,
    WAITING,
    RushTranscriptPanel,
)
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab

SAMPLE_RATE = 48000


def _write_rush(audio_path, seconds=2.0):
    samples = (0.5 * numpy.sin(numpy.linspace(0, 2000, int(SAMPLE_RATE * seconds)))).astype("float32")
    soundfile.write(str(audio_path), samples, SAMPLE_RATE)
    return audio_path


def _build_file_data(*file_paths):
    file_data = QMimeData()
    file_data.setUrls([QUrl.fromLocalFile(str(file_path)) for file_path in file_paths])
    return file_data


def _build_drag_enter(file_data):
    return QDragEnterEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, file_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _build_drop(file_data):
    return QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, file_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _drop_rushes(qtbot, rushes_tab, *audio_paths, drop_widget=None):
    """Drop the files and wait until every block is read."""
    file_data = _build_file_data(*audio_paths)  # kept alive: the event only points to it
    rushes_tab.loading.eventFilter(drop_widget or rushes_tab, _build_drop(file_data))
    qtbot.waitUntil(lambda: all(block.is_loaded() for block in rushes_tab.blocks), timeout=10000)


def _build_tab(qtbot, rush_paths=(), rush_transcripts=()):
    rushes_tab = RushesTab(rush_paths, rush_transcripts)
    qtbot.addWidget(rushes_tab)
    rushes_tab.resize(800, 600)
    return rushes_tab


def _block_names(rushes_tab):
    return [block.file_name_label.text() for block in rushes_tab.blocks]


def test_empty_tab_shows_how_to_bring_rushes(qtbot):
    rushes_tab = _build_tab(qtbot)
    assert "Drop audio files" in rushes_tab.hint_label.text()
    assert not rushes_tab.hint_label.isHidden()
    assert rushes_tab.scroll_area.isHidden()


def test_drag_of_audio_files_is_accepted_others_are_refused(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    wav_path = _write_rush(tmp_path / "take.wav")
    flac_path = _write_rush(tmp_path / "take.flac")
    text_path = tmp_path / "notes.txt"
    text_path.write_text("hello")

    audio_data = _build_file_data(wav_path, flac_path)
    audio_drag = _build_drag_enter(audio_data)
    rushes_tab.loading.eventFilter(rushes_tab, audio_drag)
    assert audio_drag.isAccepted()
    assert rushes_tab.property("dropTarget")

    mixed_data = _build_file_data(wav_path, text_path)
    mixed_drag = _build_drag_enter(mixed_data)
    rushes_tab.loading.eventFilter(rushes_tab, mixed_drag)
    assert not mixed_drag.isAccepted()


def test_a_dropped_rush_gets_a_block_with_its_name_rate_duration_and_waveform(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    audio_path = _write_rush(tmp_path / "scene_1.flac")

    with qtbot.waitSignal(rushes_tab.rushes_changed):
        _drop_rushes(qtbot, rushes_tab, audio_path)

    block = rushes_tab.blocks[0]
    assert rushes_tab.get_rush_paths() == (str(audio_path),)
    assert block.file_name_label.text() == "scene_1.flac"
    assert block.status_label.text() == "48 kHz"
    assert block.transport_bar.duration_label.text() == "/ 00:00:02.000"
    assert not block.waveform_view.isHidden()
    assert rushes_tab.hint_label.isHidden()


def test_a_second_drop_adds_a_second_block_and_an_open_file_is_not_added_twice(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    first_path = _write_rush(tmp_path / "first.wav")
    second_path = _write_rush(tmp_path / "second.ogg", seconds=1.0)
    _drop_rushes(qtbot, rushes_tab, first_path)

    _drop_rushes(qtbot, rushes_tab, second_path, drop_widget=rushes_tab.blocks[0].waveform_view.viewport())
    _drop_rushes(qtbot, rushes_tab, first_path)

    assert _block_names(rushes_tab) == ["first.wav", "second.ogg"]
    assert rushes_tab.get_rush_paths() == (str(first_path), str(second_path))


def test_several_files_dropped_at_once_keep_their_order(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    audio_paths = [_write_rush(tmp_path / f"take_{index}.wav", seconds=0.5) for index in range(3)]

    _drop_rushes(qtbot, rushes_tab, *audio_paths)

    assert _block_names(rushes_tab) == ["take_0.wav", "take_1.wav", "take_2.wav"]


def test_the_remove_button_takes_the_rush_out_of_the_episode(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    first_path = _write_rush(tmp_path / "first.wav")
    second_path = _write_rush(tmp_path / "second.wav")
    _drop_rushes(qtbot, rushes_tab, first_path, second_path)

    with qtbot.waitSignal(rushes_tab.rushes_changed):
        rushes_tab.blocks[0].remove_button.click()

    assert _block_names(rushes_tab) == ["second.wav"]
    assert rushes_tab.get_rush_paths() == (str(second_path),)
    assert first_path.exists()  # the file itself is kept

    rushes_tab.blocks[0].remove_button.click()
    assert rushes_tab.get_rush_paths() == ()
    assert not rushes_tab.hint_label.isHidden()


def test_unreadable_file_is_reported_and_its_block_goes_away(qtbot, tmp_path, monkeypatch):
    rushes_tab = _build_tab(qtbot)
    good_path = _write_rush(tmp_path / "good.wav")
    _drop_rushes(qtbot, rushes_tab, good_path)
    damaged_path = tmp_path / "damaged.mp3"
    damaged_path.write_text("not audio")
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))

    with qtbot.waitSignal(rushes_tab.loading.load_failed, timeout=10000):
        rushes_tab.add_rush_files([damaged_path])

    assert len(warnings) == 1
    assert rushes_tab.get_rush_paths() == (str(good_path),)


def test_open_button_adds_every_chosen_file(qtbot, tmp_path, monkeypatch):
    rushes_tab = _build_tab(qtbot)
    chosen_paths = [str(_write_rush(tmp_path / "take.aiff")), str(_write_rush(tmp_path / "take.mp3"))]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (chosen_paths, ""))

    rushes_tab.open_button.click()
    qtbot.waitUntil(lambda: all(block.is_loaded() for block in rushes_tab.blocks), timeout=10000)

    assert _block_names(rushes_tab) == ["take.aiff", "take.mp3"]


def test_a_time_code_typed_in_a_block_moves_its_playhead(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"))
    block = rushes_tab.blocks[0]
    time_code_field = block.transport_bar.time_code_field

    time_code_field.setText("0:01.25")
    time_code_field.returnPressed.emit()
    qtbot.waitUntil(lambda: block.waveform_view.playhead.value() == 1.25, timeout=5000)
    assert time_code_field.text() == "00:00:01.250"

    time_code_field.setText("not a time")
    time_code_field.returnPressed.emit()
    assert time_code_field.text() == "00:00:01.250"  # the current time again, nothing moved
    time_code_field.setText("99")
    time_code_field.returnPressed.emit()
    qtbot.waitUntil(lambda: block.waveform_view.playhead.value() == 2.0, timeout=5000)  # the end of the 2 s rush


def test_space_typed_in_the_time_code_does_not_play_the_rush(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"))
    block = rushes_tab.blocks[0]
    time_code_field = block.transport_bar.time_code_field
    time_code_field.setFocus()
    qtbot.waitUntil(time_code_field.hasFocus, timeout=5000)

    QTest.keyClick(time_code_field, Qt.Key.Key_Space)

    assert not block.playback.is_playing()


def test_each_block_seeks_stops_and_zooms_on_its_own(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav"))
    first_block, second_block = rushes_tab.blocks

    first_block.waveform_view.seek_requested.emit(1.5)
    first_block.transport_bar.zoom_in_button.click()

    assert first_block.transport_bar.time_code_field.text() == "00:00:01.500"
    assert first_block.waveform_view.playhead.value() == 1.5
    assert second_block.transport_bar.time_code_field.text() == "00:00:00.000"
    first_start, first_end = first_block.waveform_view.get_visible_time_range()
    assert first_end - first_start < 1.2
    assert second_block.waveform_view.get_visible_time_range() == (0, 2.0)

    first_block.transport_bar.stop_button.click()
    assert first_block.transport_bar.time_code_field.text() == "00:00:00.000"
    first_block.transport_bar.fit_button.click()
    assert first_block.waveform_view.get_visible_time_range() == (0, 2.0)


def test_one_rush_sounds_at_a_time_and_space_goes_to_the_last_one_used(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav"))
    first_block, second_block = rushes_tab.blocks
    paused_blocks = []
    for block in (first_block, second_block):
        block.pause = lambda block=block: paused_blocks.append(block)
    toggled_blocks = []
    second_block.toggle_play_pause = lambda: toggled_blocks.append(second_block)

    second_block.playback_started.emit()
    assert paused_blocks == [first_block]

    second_block.transport_bar.stop_button.click()  # using a block makes it the active one
    rushes_tab.toggle_active_rush()
    assert toggled_blocks == [second_block]


def test_zoomed_view_follows_the_playhead_while_playing(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    waveform_view = rushes_tab.blocks[0].waveform_view
    waveform_view.view_box.setXRange(0, 0.5, padding=0)

    waveform_view.set_playhead(1.2, is_playing=True)

    visible_start, visible_end = waveform_view.get_visible_time_range()
    assert visible_start <= 1.2 <= visible_end


def test_saved_rushes_are_read_when_the_tab_is_shown_and_a_missing_one_can_be_removed(qtbot, tmp_path):
    saved_path = _write_rush(tmp_path / "saved.wav")
    missing_path = tmp_path / "gone.wav"
    rushes_tab = _build_tab(qtbot, (str(saved_path), str(missing_path)))
    assert rushes_tab.blocks == []  # nothing read before the tab is shown
    assert rushes_tab.get_rush_paths() == (str(saved_path), str(missing_path))

    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks[0].is_loaded(), timeout=10000)

    missing_block = rushes_tab.blocks[1]
    assert "Missing" in missing_block.status_label.text()
    assert str(missing_path) in missing_block.status_label.text()
    missing_block.remove_button.click()
    assert rushes_tab.get_rush_paths() == (str(saved_path),)


def _write_clipped_rush(audio_path, clipped_starts_seconds):
    samples = (0.5 * numpy.sin(numpy.linspace(0, 2000, SAMPLE_RATE * 2))).astype("float32")
    for clipped_start in clipped_starts_seconds:
        first_frame = int(clipped_start * SAMPLE_RATE)
        samples[first_frame : first_frame + 50] = 1.0
    soundfile.write(str(audio_path), samples, SAMPLE_RATE)
    return audio_path


def test_a_clipped_rush_shows_its_saturations_in_red(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)

    _drop_rushes(qtbot, rushes_tab, _write_clipped_rush(tmp_path / "loud.wav", [0.5, 1.25]))

    block = rushes_tab.blocks[0]
    assert block.saturation_button.text() == "2 saturations"
    assert not block.saturation_button.isHidden()
    assert "00:00:00.500" in block.saturation_button.toolTip()
    assert "00:00:01.250" in block.saturation_button.toolTip()
    saturated_values = block.waveform_view.get_saturated_curve_values()
    assert 0 < numpy.count_nonzero(saturated_values) <= 4  # only the peaks around the two clipped passages


def test_a_clean_rush_shows_no_saturation(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)

    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "clean.wav"))

    block = rushes_tab.blocks[0]
    assert block.saturation_button.isHidden()
    assert not block.waveform_view.get_saturated_curve_values().any()


def test_the_saturation_button_goes_to_the_next_saturation_and_keeps_the_zoom(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_clipped_rush(tmp_path / "loud.wav", [0.5, 1.25]))
    block = rushes_tab.blocks[0]
    waveform_view = block.waveform_view
    waveform_view.view_box.setXRange(0, 0.2, padding=0)  # zoomed in, away from both saturations

    block.saturation_button.click()

    assert block.transport_bar.time_code_field.text() == "00:00:00.500"
    assert waveform_view.playhead.value() == 0.5
    visible_start, visible_end = waveform_view.get_visible_time_range()
    assert visible_end - visible_start == pytest.approx(0.2)
    assert visible_start < 0.5 < visible_end

    block.saturation_button.click()
    assert block.transport_bar.time_code_field.text() == "00:00:01.250"
    block.saturation_button.click()
    assert block.transport_bar.time_code_field.text() == "00:00:00.500"  # after the last: the first again


# ----- Speech to text (a fake transcriber: the real model is never run in tests) -------------

FIRST_LINE = SubtitleSegment(0.25, 0.9, "Par ici !")
SECOND_LINE = SubtitleSegment(1.2, 1.8, "Vite !")


class _FakeTranscriber:
    """Finds two lines; with a gate, waits between them until the gate opens or the transcription is cancelled."""

    def __init__(self):
        self.gate = None
        self.transcribed_paths = []
        self.was_cancelled = False

    def load_model(self):
        pass  # nothing to load

    def transcribe(self, rush_path, on_segment, on_progress, is_cancelled):
        self.transcribed_paths.append(rush_path)
        on_segment(FIRST_LINE)
        on_progress(50)
        while self.gate is not None and not self.gate.is_set():
            if is_cancelled():
                self.was_cancelled = True
                raise TranscriptionCancelledError()
            time.sleep(0.005)
        on_segment(SECOND_LINE)
        on_progress(100)
        return "fr", (FIRST_LINE, SECOND_LINE)


@pytest.fixture
def fake_speech(monkeypatch):
    """The speech model is there, new rushes are analysed on their own (the setting is off by default), and
    transcribing is instant (or held by `fake_speech.gate`)."""
    set_automatic_analysis_enabled(True)
    fake_transcriber = _FakeTranscriber()
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: True)
    monkeypatch.setattr(rush_transcription, "get_shared_speech_transcriber", lambda: fake_transcriber)
    yield fake_transcriber
    if fake_transcriber.gate is not None:
        fake_transcriber.gate.set()  # never leave a worker waiting


def _hold_transcriptions(fake_transcriber):
    fake_transcriber.gate = threading.Event()
    return fake_transcriber.gate


def _wait_for_state(qtbot, block, state):
    qtbot.waitUntil(lambda: block.transcript_panel.state == state, timeout=10000)


def test_a_dropped_rush_is_transcribed_and_its_lines_are_kept(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_tab(qtbot)
    audio_path = _write_rush(tmp_path / "take.wav")

    saved_changes = []
    rushes_tab.rushes_changed.connect(lambda: saved_changes.append("changed"))

    _drop_rushes(qtbot, rushes_tab, audio_path)
    panel = rushes_tab.blocks[0].transcript_panel
    _wait_for_state(qtbot, rushes_tab.blocks[0], DONE)

    assert len(saved_changes) == 2  # the rush, then its transcript

    assert panel.status_label.text() == "Transcript (fr): 2 lines"
    assert panel.transcript_view.rowCount() == 2
    assert panel.transcript_view.isColumnHidden(VOICE_COLUMN)  # until the voices are found
    first_row = [panel.transcript_view.item(0, column).text() for column in range(3)]
    assert first_row == ["00:00:00.250", "00:00:00.900", "Par ici !"]
    (transcript,) = rushes_tab.get_rush_transcripts()
    assert transcript.rush_path == str(audio_path)
    assert transcript.segments == (FIRST_LINE, SECOND_LINE)
    measured_speed = get_model_speed(get_chosen_speech_model().key)  # shown in Tools > Rush analysis…
    assert measured_speed.audio_seconds == pytest.approx(2.0, abs=0.1)
    assert measured_speed.elapsed_seconds >= 0


def test_rushes_are_transcribed_one_after_the_other(qtbot, tmp_path, fake_speech):
    gate = _hold_transcriptions(fake_speech)
    rushes_tab = _build_tab(qtbot)
    first_path, second_path = _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav")

    _drop_rushes(qtbot, rushes_tab, first_path, second_path)
    first_block, second_block = rushes_tab.blocks
    _wait_for_state(qtbot, first_block, TRANSCRIBING)
    qtbot.waitUntil(lambda: first_block.transcript_panel.transcript_view.rowCount() == 1)  # lines come as found

    assert second_block.transcript_panel.state == WAITING
    gate.set()
    _wait_for_state(qtbot, second_block, DONE)
    assert fake_speech.transcribed_paths == [first_path, second_path]


def test_cancel_stops_the_transcription_and_analyse_starts_it_again(qtbot, tmp_path, fake_speech):
    gate = _hold_transcriptions(fake_speech)
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    block = rushes_tab.blocks[0]
    panel = block.transcript_panel
    _wait_for_state(qtbot, block, TRANSCRIBING)

    panel.action_button.click()  # Cancel
    _wait_for_state(qtbot, block, STOPPED)

    assert fake_speech.was_cancelled
    assert panel.status_label.text() == "Transcription cancelled"
    assert panel.action_button.text() == "Analyse"
    assert rushes_tab.get_rush_transcripts() == ()
    gate.set()
    panel.action_button.click()  # Analyse
    _wait_for_state(qtbot, block, DONE)


def test_without_the_speech_model_analyse_waits_until_the_model_is_ready(qtbot, tmp_path, monkeypatch):
    fake_transcriber = _FakeTranscriber()
    is_model_there = [False]
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: is_model_there[0])
    monkeypatch.setattr(rush_transcription, "get_shared_speech_transcriber", lambda: fake_transcriber)
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    block = rushes_tab.blocks[0]
    panel = block.transcript_panel
    qtbot.waitUntil(lambda: panel.state == NOT_STARTED, timeout=10000)
    panel.action_button.click()  # Analyse, without the model

    assert panel.state == MODEL_NEEDED
    assert panel.action_button.text() == "Analyse"
    assert not panel.action_button.isEnabled()
    assert "Tools ▸ Rush analysis…" in panel.status_label.text()
    assert fake_transcriber.transcribed_paths == []
    with qtbot.waitSignal(rushes_tab.speech_settings_requested):
        panel.status_label.linkActivated.emit("speech")  # the link opens Tools ▸ Rush analysis…

    is_model_there[0] = True  # downloaded from the dialog
    rushes_tab.transcripts.start_waiting_rushes()
    _wait_for_state(qtbot, block, DONE)


def test_by_default_a_rush_waits_for_its_analyse_button(qtbot, tmp_path, fake_speech, fake_voices):
    set_automatic_analysis_enabled(False)  # the default (the fixture turns it on for the other tests)
    rushes_tab = _build_tab(qtbot)
    first_path, second_path = _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav")
    _drop_rushes(qtbot, rushes_tab, first_path, second_path)
    first_block, second_block = rushes_tab.blocks
    qtbot.waitUntil(lambda: second_block.transcript_panel.state == NOT_STARTED, timeout=10000)
    panel = first_block.transcript_panel

    assert panel.state == NOT_STARTED
    assert panel.status_label.text() == "Not analysed yet"
    assert panel.action_button.text() == "Analyse"
    assert panel.action_button.isEnabled()
    assert fake_speech.transcribed_paths == []

    panel.action_button.click()  # Analyse: this rush only, its transcription then its voices
    _wait_for_state(qtbot, first_block, DONE)
    _wait_for_voices(qtbot, first_block)
    assert fake_speech.transcribed_paths == [first_path]
    assert second_block.transcript_panel.state == NOT_STARTED
    assert second_block.voices_panel.isHidden()

    rushes_tab.automatic_analysis_action.trigger()  # Analyse new rushes automatically: the waiting rush stays as it is…
    rushes_tab.start_waiting_rushes()
    assert second_block.transcript_panel.state == NOT_STARTED
    third_path = _write_rush(tmp_path / "third.wav")
    _drop_rushes(qtbot, rushes_tab, third_path)  # …a new one is analysed
    _wait_for_state(qtbot, rushes_tab.blocks[2], DONE)
    _wait_for_voices(qtbot, rushes_tab.blocks[2])
    assert fake_speech.transcribed_paths == [first_path, third_path]


def test_the_tab_and_the_dialog_show_the_same_automatic_analysis_setting(qtbot):
    rushes_tab = _build_tab(qtbot)
    assert not rushes_tab.automatic_analysis_action.isChecked()
    assert rushes_tab.automatic_analysis_action.text() == "Analyse new rushes automatically"

    set_automatic_analysis_enabled(True)  # from Tools > Rush analysis…
    rushes_tab.show()

    assert rushes_tab.automatic_analysis_action.isChecked()
    rushes_tab.automatic_analysis_action.trigger()
    assert not is_automatic_analysis_enabled()


def test_a_rush_whose_file_changed_waits_to_be_analysed_again(qtbot, tmp_path, fake_speech):
    set_automatic_analysis_enabled(False)
    audio_path = _write_rush(tmp_path / "changed.wav")
    old_transcript = replace(build_rush_transcript(audio_path, "fr", (FIRST_LINE,)), file_size=1)
    rushes_tab = _build_tab(qtbot, (str(audio_path),), (old_transcript,))

    rushes_tab.show()
    qtbot.waitUntil(
        lambda: rushes_tab.blocks and rushes_tab.blocks[0].transcript_panel.state == NOT_STARTED, timeout=10000
    )

    panel = rushes_tab.blocks[0].transcript_panel
    assert panel.status_label.text() == "The audio file changed since it was transcribed"
    assert panel.action_button.text() == "Analyse again"
    assert panel.transcript_view.rowCount() == 1  # its lines stay until it is analysed again
    assert fake_speech.transcribed_paths == []


def test_a_saved_transcript_is_shown_without_transcribing_again(qtbot, tmp_path, fake_speech):
    audio_path = _write_rush(tmp_path / "saved.wav")
    saved_transcript = build_rush_transcript(audio_path, "fr", (SubtitleSegment(0.0, 1.0, "Déjà fait."),))
    rushes_tab = _build_tab(qtbot, (str(audio_path),), (saved_transcript,))
    assert rushes_tab.get_rush_transcripts() == (saved_transcript,)  # before the tab is shown

    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)

    assert rushes_tab.blocks[0].transcript_panel.state == DONE
    assert rushes_tab.blocks[0].transcript_panel.transcript_view.item(0, 2).text() == "Déjà fait."
    assert fake_speech.transcribed_paths == []
    assert rushes_tab.get_rush_transcripts() == (saved_transcript,)


def test_a_rush_whose_file_changed_is_transcribed_again(qtbot, tmp_path, fake_speech):
    audio_path = _write_rush(tmp_path / "changed.wav")
    old_transcript = replace(build_rush_transcript(audio_path, "fr", ()), file_size=1)
    rushes_tab = _build_tab(qtbot, (str(audio_path),), (old_transcript,))

    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].transcript_panel.state == DONE, timeout=10000)
    qtbot.waitUntil(lambda: len(rushes_tab.get_rush_transcripts()[0].segments) == 2, timeout=10000)

    assert fake_speech.transcribed_paths == [audio_path]


def test_removing_a_rush_cancels_its_transcription(qtbot, tmp_path, fake_speech):
    _hold_transcriptions(fake_speech)
    rushes_tab = _build_tab(qtbot)
    audio_path = _write_rush(tmp_path / "take.wav")
    _drop_rushes(qtbot, rushes_tab, audio_path)
    _wait_for_state(qtbot, rushes_tab.blocks[0], TRANSCRIBING)

    rushes_tab.blocks[0].remove_button.click()

    qtbot.waitUntil(lambda: fake_speech.was_cancelled, timeout=10000)
    qtbot.waitUntil(lambda: not rush_transcription.get_rush_transcription().is_busy_with(audio_path), timeout=10000)


def test_a_progress_bar_shows_while_transcribing(qtbot, tmp_path, fake_speech):
    gate = _hold_transcriptions(fake_speech)
    rushes_tab = _build_tab(qtbot)
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "first.wav"), _write_rush(tmp_path / "second.wav"))
    first_panel = rushes_tab.blocks[0].transcript_panel
    second_panel = rushes_tab.blocks[1].transcript_panel

    qtbot.waitUntil(lambda: first_panel.progress_bar.value() == 50, timeout=10000)  # after on_progress(50)
    assert not first_panel.progress_bar.isHidden()
    assert first_panel.status_label.text() == "Transcribing… 50 %"
    assert second_panel.progress_bar.isHidden()  # waiting for its turn

    gate.set()
    _wait_for_state(qtbot, rushes_tab.blocks[1], DONE)
    assert first_panel.progress_bar.isHidden()


def test_the_bar_is_busy_while_the_model_loads(qtbot):
    panel = RushTranscriptPanel()
    qtbot.addWidget(panel)

    panel.show_transcribing(None)  # started: no progress known yet

    assert panel.progress_bar.maximum() == 0  # busy, no value
    assert not panel.progress_bar.isHidden()
    assert panel.status_label.text() == "Loading the speech model…"


def test_a_mouse_click_or_enter_on_a_line_moves_the_playhead_there(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    block = rushes_tab.blocks[0]
    _wait_for_state(qtbot, block, DONE)
    transcript_view = block.transcript_panel.transcript_view
    second_line_center = transcript_view.visualItemRect(transcript_view.item(1, 0)).center()

    QTest.mouseClick(
        transcript_view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, second_line_center
    )

    assert block.transport_bar.time_code_field.text() == "00:00:01.200"
    assert block.waveform_view.playhead.value() == 1.2

    transcript_view.itemActivated.emit(transcript_view.item(0, 0))  # Enter, or a double-click on the times
    assert block.transport_bar.time_code_field.text() == "00:00:00.250"


def _build_transcribed_tab(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    _wait_for_state(qtbot, rushes_tab.blocks[0], DONE)
    return rushes_tab


def test_a_line_text_is_corrected_with_f2_and_saved(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    transcript_view = rushes_tab.blocks[0].transcript_panel.transcript_view
    saved_changes = []
    rushes_tab.rushes_changed.connect(lambda: saved_changes.append("changed"))

    transcript_view.setCurrentCell(0, 2)
    QTest.keyClick(transcript_view, Qt.Key.Key_F2)
    editor = transcript_view.viewport().findChild(QLineEdit)  # the cell's editor
    assert editor is not None
    editor.setText("Par là !")  # QTest cannot type accented letters
    QTest.keyClick(editor, Qt.Key.Key_Return)

    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].segments[0].text == "Par là !")
    assert saved_changes == ["changed"]


def test_delete_line_removes_it_from_the_transcript(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    transcript_view = rushes_tab.blocks[0].transcript_panel.transcript_view

    transcript_view.delete_requested.emit(0)  # the row's right-click menu

    assert transcript_view.rowCount() == 1
    assert rushes_tab.get_rush_transcripts()[0].segments == (SECOND_LINE,)


# ----- Select a passage on the waveform and add a transcript line ----------------------------


def _waveform_point(waveform_view, seconds):
    """Where `seconds` is in the waveform's viewport (the middle of its height)."""
    scene_point = waveform_view.view_box.mapViewToScene(QPointF(seconds, 0))
    return waveform_view.mapFromScene(scene_point)


def _hover(viewport, point):
    """The mouse comes over `point` before pressing, as a real mouse does (items under it may claim the drag)."""
    hover_event = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(point),
        QPointF(viewport.mapToGlobal(point)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QTest.qWait(15)  # pyqtgraph drops mouse moves closer than 10 ms
    QApplication.sendEvent(viewport, hover_event)
    QTest.qWait(15)


def _drag_on_waveform(waveform_view, from_seconds, to_seconds, modifiers=Qt.KeyboardModifier.NoModifier):
    """A real mouse drag: press, a few moves with the button held, release."""
    viewport = waveform_view.viewport()
    start_point = _waveform_point(waveform_view, from_seconds)
    end_point = _waveform_point(waveform_view, to_seconds)
    _hover(viewport, start_point)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, modifiers, start_point)
    for step in range(1, 6):
        move_point = start_point + (end_point - start_point) * step / 5
        move_event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(move_point),
            QPointF(viewport.mapToGlobal(move_point)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            modifiers,
        )
        QApplication.sendEvent(viewport, move_event)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, modifiers, end_point)


def _menu_action(block, action_text):
    waveform_menu = block.build_waveform_menu()
    return next(action for action in waveform_menu.actions() if action.text() == action_text)


def test_a_drag_selects_a_passage_and_a_line_is_added_for_it(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    waveform_view = block.waveform_view

    _drag_on_waveform(waveform_view, 0.95, 1.15)

    selection_start, selection_end = waveform_view.get_selection()
    assert selection_start == pytest.approx(0.95, abs=0.02)
    assert selection_end == pytest.approx(1.15, abs=0.02)
    add_line_action = _menu_action(block, "Add a transcript line")
    assert add_line_action.isEnabled()

    add_line_action.trigger()

    transcript_view = block.transcript_panel.transcript_view
    assert transcript_view.rowCount() == 3
    assert transcript_view.item(1, 0).text().startswith("00:00:00.9")
    assert transcript_view.state() == QAbstractItemView.State.EditingState  # its text is open for typing
    assert waveform_view.get_selection() is None
    new_line = rushes_tab.get_rush_transcripts()[0].segments[1]
    assert (new_line.start_seconds, new_line.text) == (pytest.approx(0.95, abs=0.02), "")


def test_a_hand_made_line_starts_a_transcript_when_there_is_none(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: False)
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    block = rushes_tab.blocks[0]

    _drag_on_waveform(block.waveform_view, 0.5, 1.0)
    _menu_action(block, "Add a transcript line").trigger()

    (transcript,) = rushes_tab.get_rush_transcripts()
    assert len(transcript.segments) == 1
    assert block.transcript_panel.status_label.text() == "Transcript: 1 lines"


def test_no_line_can_be_added_while_the_rush_is_transcribed_or_without_a_selection(qtbot, tmp_path, fake_speech):
    _hold_transcriptions(fake_speech)
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))
    block = rushes_tab.blocks[0]
    assert not _menu_action(block, "Add a transcript line").isEnabled()  # no selection

    _wait_for_state(qtbot, block, TRANSCRIBING)
    _drag_on_waveform(block.waveform_view, 0.5, 1.0)

    assert not _menu_action(block, "Add a transcript line").isEnabled()


def test_a_click_clears_the_selection_and_shift_drag_pans_without_selecting(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    waveform_view = rushes_tab.blocks[0].waveform_view
    _drag_on_waveform(waveform_view, 0.5, 1.0)
    QTest.mouseClick(waveform_view.viewport(), Qt.MouseButton.LeftButton, pos=_waveform_point(waveform_view, 1.5))
    assert waveform_view.get_selection() is None

    waveform_view.view_box.setXRange(0.5, 1.0, padding=0)
    qtbot.wait(QApplication.doubleClickInterval() + 50)  # else the next press makes a double-click
    _drag_on_waveform(waveform_view, 0.9, 0.6, Qt.KeyboardModifier.ShiftModifier)

    visible_start, _visible_end = waveform_view.get_visible_time_range()
    assert visible_start > 0.6  # moved to later times
    assert waveform_view.get_selection() is None


# ----- Clips linked to the script's dialogs, kinds of take -------------------------------------

LINKING_SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Par ici !"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Vite, la porte est fermée !"),
]


def _build_linked_tab(qtbot, tmp_path, fake_speech):
    """A transcribed rush ("Par ici !", "Vite !") and a script: the first clip is linked to NELI's dialog."""
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    rushes_tab.set_script(analyze_script_elements(LINKING_SCRIPT, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    transcript_view = rushes_tab.blocks[0].transcript_panel.transcript_view
    qtbot.waitUntil(lambda: transcript_view.item(0, DIALOG_COLUMN).text() != "", timeout=5000)
    return rushes_tab, transcript_view


def _menu_entry(menu, text):
    for action in menu.actions():
        if action.text() == text:
            return action
        if action.menu() is not None and (found_action := _menu_entry(action.menu(), text)) is not None:
            return found_action
    return None


def test_a_change_of_casting_links_the_rushes_again(qtbot, tmp_path, fake_speech):
    rushes_tab, _transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    linking = rushes_tab.dialog_linking
    qtbot.waitUntil(lambda: not linking.is_running(), timeout=5000)
    neli = ProjectCharacter("c1", "Neli", script_names=("NELI",), actor_id="pomme")

    rushes_tab.set_project_characters((neli,))
    assert linking.is_running()  # Neli is cast now: linked again
    qtbot.waitUntil(lambda: not linking.is_running(), timeout=5000)

    rushes_tab.set_project_characters((neli,))
    assert not linking.is_running()  # the same casting: nothing to do


def test_a_takes_kind_tooltip_says_how_alike_it_is_to_its_dialog(qtbot, tmp_path, fake_speech):
    _rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    assert transcript_view.item(0, KIND_COLUMN).toolTip() == "Similarity to its dialog: 100 %"


def test_clips_are_linked_to_the_script_and_shown_in_italics(qtbot, tmp_path, fake_speech):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)

    assert transcript_view.item(0, DIALOG_COLUMN).text() == "NELI: Par ici !"
    assert transcript_view.item(0, KIND_COLUMN).text() == "Good take"
    assert transcript_view.item(0, KIND_COLUMN).font().italic()  # found automatically
    assert transcript_view.item(1, DIALOG_COLUMN).text() == ""  # "Vite !": one word in common is not enough
    assert transcript_view.item(1, KIND_COLUMN).text() == ""
    assert rushes_tab.get_rush_transcripts()[0].clip_marks[0].kind == TakeKind.GOOD


def test_the_users_kind_and_unlink_are_kept_by_the_linking(qtbot, tmp_path, fake_speech):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)

    _menu_entry(transcript_view.build_row_menu(0), "Unlink").trigger()
    _menu_entry(transcript_view.build_row_menu(1), "Improvisation").trigger()
    rushes_tab.dialog_linking.link_now()
    qtbot.waitUntil(lambda: not rushes_tab.dialog_linking.is_running(), timeout=5000)

    first_marks, second_marks = rushes_tab.get_rush_transcripts()[0].clip_marks
    assert first_marks.link is None and first_marks.is_link_set_by_user  # not linked again
    assert (second_marks.kind, second_marks.is_kind_set_by_user) == (TakeKind.IMPROVISATION, True)
    assert transcript_view.item(0, DIALOG_COLUMN).text() == ""
    assert not _menu_entry(transcript_view.build_row_menu(0), "Unlink").isEnabled()
    assert transcript_view.item(1, KIND_COLUMN).text() == "Improvisation"
    assert not transcript_view.item(1, KIND_COLUMN).font().italic()  # the user's


def test_link_to_a_dialog_uses_the_dialog_chosen_in_the_picker(qtbot, tmp_path, fake_speech, monkeypatch):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    chosen_dialogs = []

    def choose_joes_dialog(picker):
        chosen_dialogs.append(picker.get_chosen_dialog())  # opens on the closest dialog
        picker.dialogs_table.selectRow(1)
        return True

    monkeypatch.setattr(DialogPickerDialog, "exec", choose_joes_dialog)

    _menu_entry(transcript_view.build_row_menu(0), "Link to a dialog…").trigger()

    assert chosen_dialogs[0].speaker == "NELI"  # "Par ici !" is NELI's
    assert transcript_view.item(0, DIALOG_COLUMN).text() == "JOE: Vite, la porte est fermée !"
    assert rushes_tab.get_rush_transcripts()[0].clip_marks[0].is_link_set_by_user


# ----- Join, split, copy ------------------------------------------------------------------------


def test_join_with_the_next_line_and_split_at_the_playhead(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" 0.25–0.9, "Vite !" 1.2–1.8
    block = rushes_tab.blocks[0]
    transcript_view = block.transcript_panel.transcript_view

    _menu_entry(transcript_view.build_row_menu(0), "Join with the next line").trigger()

    (joined_clip,) = rushes_tab.get_rush_transcripts()[0].segments
    assert joined_clip == SubtitleSegment(0.25, 1.8, "Par ici ! Vite !")
    assert transcript_view.rowCount() == 1
    assert not _menu_entry(transcript_view.build_row_menu(0), "Join with the next line").isEnabled()

    assert not _menu_entry(transcript_view.build_row_menu(0), "Split at the playhead").isEnabled()  # playhead at 0
    block.playback.seek(1.0)
    _menu_entry(transcript_view.build_row_menu(0), "Split at the playhead").trigger()

    split_transcript = rushes_tab.get_rush_transcripts()[0]
    assert [(segment.start_seconds, segment.end_seconds) for segment in split_transcript.segments] == [
        (0.25, 1.0),
        (1.0, 1.8),
    ]
    assert split_transcript.clip_marks[1].is_kept_apart  # the linking will not join them again


def test_time_codes_and_lines_are_copied(qtbot, tmp_path, fake_speech):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    transcript_view = rushes_tab.blocks[0].transcript_panel.transcript_view
    clipboard = QApplication.clipboard()

    _menu_entry(transcript_view.build_row_menu(0), "Copy time codes").trigger()
    assert clipboard.text() == "00:00:00.250 – 00:00:00.900"
    _menu_entry(transcript_view.build_row_menu(1), "Copy line").trigger()
    assert clipboard.text() == "00:00:01.200 – 00:00:01.800  Vite !"

    transcript_view.setCurrentCell(1, 0)
    QTest.keySequence(transcript_view, QKeySequence(QKeySequence.StandardKey.Copy))
    assert clipboard.text() == "00:00:01.200"


# ----- Volume: drag up or down, reset ---------------------------------------------------------


def _drag_up_on_waveform(waveform_view, at_seconds, up_pixels):
    """A real vertical mouse drag (press, moves with the button held, release)."""
    viewport = waveform_view.viewport()
    start_point = _waveform_point(waveform_view, at_seconds)
    end_point = start_point - QPoint(0, up_pixels)
    _hover(viewport, start_point)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start_point)
    for step in range(1, 7):
        move_point = start_point + (end_point - start_point) * step / 6
        move_event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(move_point),
            QPointF(viewport.mapToGlobal(move_point)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QTest.qWait(15)  # pyqtgraph drops mouse moves closer than 10 ms (as a hand never sends them)
        QApplication.sendEvent(viewport, move_event)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end_point)


def _build_loaded_tab(qtbot, tmp_path):
    rushes_tab = _build_tab(qtbot)
    rushes_tab.show()
    _drop_rushes(qtbot, rushes_tab, _write_rush(tmp_path / "take.wav"))  # 2 s at 0.5 amplitude
    return rushes_tab


def test_dragging_up_on_a_selection_makes_only_it_louder(qtbot, tmp_path):
    rushes_tab = _build_loaded_tab(qtbot, tmp_path)
    block = rushes_tab.blocks[0]
    waveform_view = block.waveform_view
    _drag_on_waveform(waveform_view, 0.5, 1.0)
    qtbot.wait(QApplication.doubleClickInterval() + 50)
    saved_changes = []
    rushes_tab.rushes_changed.connect(lambda: saved_changes.append("changed"))

    _drag_up_on_waveform(waveform_view, 0.75, 24)  # about +6 dB

    (passage,) = block.volume.rush_gain.passages
    assert (passage.start_seconds, passage.end_seconds) == pytest.approx((0.5, 1.0), abs=0.02)
    assert 4.5 <= passage.gain_db <= 7.0
    peak_times = waveform_view._peaks.get_peak_times()
    drawn_maximums = waveform_view.get_drawn_maximums()
    assert drawn_maximums[(peak_times > 0.6) & (peak_times < 0.9)].min() > 0.8  # 0.5 made about twice as loud
    assert drawn_maximums[peak_times > 1.2].max() == pytest.approx(0.5, abs=0.01)  # outside: unchanged
    assert waveform_view.get_selection() is not None  # the selection stays
    assert saved_changes == ["changed"]  # once, when the drag is let go
    assert block.volume_note_label.text() == "Volume changed"
    assert rushes_tab.get_rush_gains()[0][1] == block.volume.rush_gain


def test_without_a_selection_the_whole_rush_changes_and_a_sideways_drag_still_selects(qtbot, tmp_path):
    rushes_tab = _build_loaded_tab(qtbot, tmp_path)
    block = rushes_tab.blocks[0]

    _drag_up_on_waveform(block.waveform_view, 1.0, -24)  # down: quieter

    (passage,) = block.volume.rush_gain.passages
    assert (passage.start_seconds, passage.end_seconds) == (0.0, 2.0)
    assert passage.gain_db < -4.0
    qtbot.wait(QApplication.doubleClickInterval() + 50)
    _drag_on_waveform(block.waveform_view, 0.2, 0.6)
    assert block.waveform_view.get_selection() is not None
    assert len(block.volume.rush_gain.passages) == 1  # a sideways drag changes no volume


def test_the_volume_is_reset_from_the_right_click(qtbot, tmp_path):
    rushes_tab = _build_loaded_tab(qtbot, tmp_path)
    block = rushes_tab.blocks[0]
    block.volume.set_gain(with_gain_added(with_gain_added(RushGain(), 0.0, 2.0, 3.0), 0.5, 1.0, 3.0))
    block.waveform_view.selection.setRegion((0.5, 1.0))
    block.waveform_view.selection.setVisible(True)

    _menu_action(block, "Reset volume of the selection").trigger()

    assert block.volume.rush_gain.passages == (GainPassage(0.0, 0.5, 3.0), GainPassage(1.0, 2.0, 3.0))
    _menu_action(block, "Reset volume of the rush").trigger()
    assert block.volume.rush_gain == RushGain()
    assert not _menu_action(block, "Reset volume of the rush").isEnabled()
    assert block.volume_note_label.text() == ""


def test_saved_volume_changes_come_back_with_the_rush(qtbot, tmp_path):
    audio_path = _write_rush(tmp_path / "saved.wav")
    saved_gain = with_gain_added(RushGain(), 0.0, 1.0, 6.0)
    rushes_tab = RushesTab((str(audio_path),), (), ((str(audio_path), saved_gain),))
    qtbot.addWidget(rushes_tab)
    assert rushes_tab.get_rush_gains() == ((str(audio_path), saved_gain),)  # before the tab is shown

    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)

    assert rushes_tab.blocks[0].volume.rush_gain == saved_gain
    assert rushes_tab.get_rush_gains() == ((str(audio_path), saved_gain),)


def test_the_block_shows_the_characters_detected_in_the_rush(qtbot, tmp_path, fake_speech):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    block = rushes_tab.blocks[0]
    assert block.characters_label.get_plain_text() == "NELI"  # the completeness is analysed on demand
    assert block.characters_label.toolTip() == "NELI: 1 take\nAnalyse completeness to see the dialogs still to record"
    assert not block.completeness_button.isHidden()
    with qtbot.assertNotEmitted(block.characters_label.missing_dialogs_requested):
        block.characters_label.linkActivated.emit("0")  # nothing to show yet

    block.completeness_button.click()

    assert block.characters_label.get_plain_text() == "NELI 100 %"  # her only dialog has a take
    assert block.characters_label.toolTip().startswith("NELI: 1 take, 1 of 1 dialogs recorded\n")
    assert block.completeness_button.isHidden()

    _menu_entry(transcript_view.build_row_menu(0), "Unlink").trigger()
    assert block.characters_label.get_speakers() == []

    joes_dialog = next(line for line in rushes_tab.dialog_linking.dialog_lines if line.speaker == "JOE")
    block.transcript_panel.link_to(0, joes_dialog)
    block.transcript_panel.link_to(1, joes_dialog)
    assert block.characters_label.get_plain_text() == "JOE 100 %"
    assert block.characters_label.toolTip().startswith("JOE: 2 takes, 1 of 1 dialogs recorded\n")


# ----- The voices of a rush, and the outtakes (a fake voice model: the real one is never run in tests) -----


class _FakeVoiceEmbedder:
    def compute_signatures(self, rush_path, clip_times, on_progress, is_cancelled):
        on_progress(100)
        return numpy.zeros((len(clip_times), 2), dtype="float32")


@pytest.fixture
def fake_voices(monkeypatch):
    """The voice model is there; each clip in turn is said by voice 1, then voice 2 ("Par ici !" 1, "Vite !" 2)."""
    monkeypatch.setattr(rushes_voices, "is_voice_model_downloaded", lambda: True)
    monkeypatch.setattr(rush_voices, "get_shared_voice_embedder", lambda: _FakeVoiceEmbedder())
    monkeypatch.setattr(
        rush_voices, "group_voices", lambda _signatures, durations: tuple(1 + row % 2 for row in range(len(durations)))
    )


def _wait_for_voices(qtbot, block):
    qtbot.waitUntil(lambda: block.voices_panel.state == rush_voices_panel.DONE, timeout=10000)


def test_after_its_transcription_the_voices_of_a_rush_are_found(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, _transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    voices_panel = block.voices_panel

    assert [marks.voice for marks in rushes_tab.get_rush_transcripts()[0].clip_marks] == [1, 2]  # saved
    assert voices_panel.status_label.text().startswith("2 voices in this rush")
    assert sorted(voices_panel.voice_rows) == [1, 2]
    assert voices_panel.voice_rows[1].description_label.text() == 'Voice 1 · 1 clip · <a href="0">NELI</a>'
    assert voices_panel.voice_rows[2].description_label.text() == "Voice 2 · 1 clip"
    assert voices_panel.voice_rows[1].choice_buttons.checkedId() == 0  # every voice plays at first


def test_a_voice_set_aside_as_outtakes_is_never_a_take(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    assert block.characters_label.get_speakers() == ["NELI"]

    block.voices_panel.voice_rows[1].choice_buttons.button(1).click()  # Outtakes: the director, say
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is None, timeout=5000)

    (transcript,) = rushes_tab.get_rush_transcripts()
    assert transcript.outtake_voices == frozenset({1})
    assert transcript.clip_marks[0].link is None
    assert block.characters_label.get_speakers() == []
    assert block.voices_panel.voice_rows[1].choice_buttons.checkedId() == 1
    assert transcript_view.item(0, KIND_COLUMN).text() == "Outtake"  # kept, greyed
    assert (
        transcript_view.item(0, TEXT_COLUMN).foreground().color()
        != transcript_view.item(1, TEXT_COLUMN).foreground().color()
    )
    assert not _menu_entry(transcript_view.build_row_menu(0), "Link to a dialog…").isEnabled()

    block.voices_panel.voice_rows[1].choice_buttons.button(0).click()  # Plays again
    qtbot.waitUntil(lambda: transcript_view.item(0, DIALOG_COLUMN).text() == "NELI: Par ici !", timeout=5000)
    assert block.characters_label.get_speakers() == ["NELI"]


def test_the_play_button_of_a_voice_plays_its_clips_one_after_the_other(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    played_clips = []
    block.play_clip = lambda start_seconds, end_seconds: played_clips.append((start_seconds, end_seconds))

    block.voices_panel.voice_rows[2].play_button.click()
    block.voices_panel.voice_rows[2].play_button.click()  # its only clip, again

    assert played_clips == [(1.2, 1.8), (1.2, 1.8)]


def test_without_the_voice_model_the_voices_wait_for_it(qtbot, tmp_path, fake_speech, fake_voices, monkeypatch):
    is_model_there = [False]
    monkeypatch.setattr(rushes_voices, "is_voice_model_downloaded", lambda: is_model_there[0])
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    voices_panel = rushes_tab.blocks[0].voices_panel
    qtbot.waitUntil(lambda: voices_panel.state == rush_voices_panel.MODEL_NEEDED, timeout=5000)

    assert "Tools ▸ Rush analysis…" in voices_panel.status_label.text()
    assert not voices_panel.action_button.isEnabled()
    with qtbot.waitSignal(rushes_tab.speech_settings_requested):
        voices_panel.status_label.linkActivated.emit("voices")

    is_model_there[0] = True  # downloaded from the dialog
    rushes_tab.start_waiting_rushes()
    _wait_for_voices(qtbot, rushes_tab.blocks[0])


def test_find_the_voices_looks_for_the_voices_of_a_rush_transcribed_before(qtbot, tmp_path, fake_speech, fake_voices):
    audio_path = _write_rush(tmp_path / "take.wav")
    saved_transcript = build_rush_transcript(audio_path, "fr", (FIRST_LINE, SECOND_LINE))
    rushes_tab = _build_tab(qtbot, (str(audio_path),), (saved_transcript,))
    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)
    block = rushes_tab.blocks[0]
    voices_panel = block.voices_panel

    assert voices_panel.state == rush_voices_panel.NOT_FOUND
    assert voices_panel.status_label.text() == "Voices not looked for yet"
    voices_panel.action_button.click()  # Find the voices
    _wait_for_voices(qtbot, block)


def test_the_voice_column_shows_each_clips_voice_and_a_clip_can_change_voice(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)

    assert not transcript_view.isColumnHidden(VOICE_COLUMN)
    assert [transcript_view.item(row, VOICE_COLUMN).text() for row in range(2)] == ["1", "2"]
    block.voices_panel.voice_rows[2].choice_buttons.button(1).click()  # voice 2 set aside
    assert _menu_entry(transcript_view.build_row_menu(0), "Voice 2 (outtakes)") is not None

    _menu_entry(transcript_view.build_row_menu(0), "Voice 2 (outtakes)").trigger()  # grouped wrong: the director's
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is None, timeout=5000)

    assert transcript_view.item(0, VOICE_COLUMN).text() == "2"
    assert transcript_view.item(0, KIND_COLUMN).text() == "Outtake"
    assert rushes_tab.get_rush_transcripts()[0].clip_marks[0].voice == 2
    assert block.voices_panel.status_label.text() == "One voice in this rush"  # all its clips are voice 2 now


def test_a_click_on_a_character_of_a_voice_goes_through_its_clips(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    nelis_dialog = next(line for line in rushes_tab.dialog_linking.dialog_lines if line.speaker == "NELI")
    third_row = block.transcript_panel.add_line(1.85, 1.95, block.rush_path)  # a line added by hand
    block.transcript_panel.set_voice(third_row, 1)
    block.transcript_panel.link_to(third_row, nelis_dialog)  # NELI twice in voice 1 (rows 0 and 2)
    block.transcript_panel.link_to(1, nelis_dialog)  # and once in voice 2: not one of voice 1's clips
    names_label = block.voices_panel.voice_rows[1].description_label
    assert names_label.toolTip() == "Click a character to go through its clips"

    visited = []
    for _click in range(3):
        names_label.linkActivated.emit("0")  # NELI
        visited.append((transcript_view.currentRow(), block.transport_bar.time_code_field.text()))

    assert visited == [(0, "00:00:00.250"), (2, "00:00:01.850"), (0, "00:00:00.250")]  # back to the first


def test_a_click_on_a_kind_cell_opens_the_kinds_at_once(qtbot, tmp_path, fake_speech):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    block = rushes_tab.blocks[0]

    transcript_view.cellClicked.emit(0, KIND_COLUMN)
    kind_menu = transcript_view.kind_menu
    assert [action.text() for action in kind_menu.actions() if not action.isSeparator()] == [
        "Good take",
        "Bad take",
        "Not a take",
        "Improvisation",
        "Outtake",
        "Blooper",
        "No kind",
    ]
    assert _menu_entry(kind_menu, "Good take").isChecked()

    _menu_entry(kind_menu, "Blooper").trigger()  # set aside, kept for the bloopers
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is None, timeout=5000)
    rushes_tab.dialog_linking.link_now()
    qtbot.waitUntil(lambda: not rushes_tab.dialog_linking.is_running(), timeout=5000)

    assert transcript_view.item(0, KIND_COLUMN).text() == "Blooper"
    assert not transcript_view.item(0, KIND_COLUMN).font().italic()  # the user's
    assert transcript_view.item(0, DIALOG_COLUMN).text() == ""
    assert (
        transcript_view.item(0, TEXT_COLUMN).foreground().color()
        != transcript_view.item(1, TEXT_COLUMN).foreground().color()
    )
    assert block.characters_label.get_speakers() == []


def test_a_clip_of_a_voice_set_aside_can_be_kinded_a_take_again(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    block.voices_panel.voice_rows[1].choice_buttons.button(1).click()  # voice 1 set aside
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is None, timeout=5000)
    assert transcript_view.item(0, KIND_COLUMN).text() == "Outtake"
    assert transcript_view.item(0, KIND_COLUMN).font().italic()  # from its voice

    transcript_view.cellClicked.emit(0, KIND_COLUMN)
    _menu_entry(transcript_view.kind_menu, "Good take").trigger()  # this one is really played
    qtbot.waitUntil(lambda: transcript_view.item(0, DIALOG_COLUMN).text() == "NELI: Par ici !", timeout=5000)

    assert transcript_view.item(0, KIND_COLUMN).text() == "Good take"
    assert (
        transcript_view.item(0, TEXT_COLUMN).foreground().color()
        == transcript_view.item(1, TEXT_COLUMN).foreground().color()
    )
    assert block.characters_label.get_speakers() == ["NELI"]


def test_two_voices_found_for_one_actor_are_merged_with_same_voice(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    nelis_dialog = next(line for line in rushes_tab.dialog_linking.dialog_lines if line.speaker == "NELI")
    block.transcript_panel.link_to(1, nelis_dialog)  # both voices play NELI: one actor split in two
    voices_panel = block.voices_panel
    similar_voices_panel = voices_panel.similar_voices_panel

    assert voices_panel.similar_voices_section.header_button.text().endswith("Similar voices (1)")
    (voice_pair,) = similar_voices_panel._pairs
    assert similar_voices_panel.describe_pair(voice_pair).description_html.startswith(
        "<b>Voice 1</b> (1 clip) · <b>Voice 2</b> (1 clip) — <i>probably the same actor</i>"
    )

    similar_voices_panel.focus_first_pair()
    with qtbot.waitSignal(rushes_tab.rushes_changed):
        similar_voices_panel._pair_rows[0].findChildren(QPushButton)[0].click()  # Same voice, keeping voice 1

    assert [marks.voice for marks in rushes_tab.get_rush_transcripts()[0].clip_marks] == [1, 1]  # saved
    assert [transcript_view.item(row, VOICE_COLUMN).text() for row in range(2)] == ["1", "1"]
    assert voices_panel.status_label.text() == "One voice in this rush"
    assert voices_panel.similar_voices_section.isHidden()


def test_voices_said_different_are_not_proposed_again(qtbot, tmp_path, fake_speech, fake_voices):
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    block = rushes_tab.blocks[0]
    _wait_for_voices(qtbot, block)
    similar_voices_panel = block.voices_panel.similar_voices_panel
    assert similar_voices_panel.pair_count() == 1

    similar_voices_panel._pair_rows[0].findChildren(QPushButton)[1].click()  # Different

    assert similar_voices_panel.pair_count() == 0
    assert rushes_tab.get_rush_transcripts()[0].different_voice_pairs == frozenset({(1, 2)})
    assert sorted(block.voices_panel.voice_rows) == [1, 2]  # both voices stay


def test_a_character_barely_recorded_in_the_rush_is_an_outtake_and_says_why(qtbot, tmp_path, fake_speech):
    """NELI has 5 dialogs; the rush has one of them: she was not recorded here, it is a linking mistake."""
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    neli_dialogs = ["Par ici !", "La porte est fermée.", "Attends-moi.", "Je ne vois rien.", "On y va."]
    script = [ScriptElement(ScriptElementType.SCENE, "SCÈNE 1")]
    for neli_dialog in neli_dialogs:
        script += [
            ScriptElement(ScriptElementType.CHARACTER, "NELI"),
            ScriptElement(ScriptElementType.DIALOG, neli_dialog),
            ScriptElement(ScriptElementType.CHARACTER, "JOE"),
            ScriptElement(ScriptElementType.DIALOG, "Bien."),
        ]
    rushes_tab.set_script(analyze_script_elements(script, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    transcript_view = rushes_tab.blocks[0].transcript_panel.transcript_view
    qtbot.waitUntil(lambda: transcript_view.item(0, KIND_COLUMN).text() == "Outtake", timeout=5000)

    kind_item = transcript_view.item(0, KIND_COLUMN)
    assert kind_item.font().italic()  # found by the linking
    assert kind_item.toolTip().startswith("Probably not a dialog of NELI: only 1 of their 5 dialogs")
    assert transcript_view.item(0, DIALOG_COLUMN).text() == ""
    assert rushes_tab.blocks[0].characters_label.get_speakers() == []


def test_a_double_click_on_a_clips_dialog_asks_to_show_it_in_the_script(qtbot, tmp_path, fake_speech):
    rushes_tab, transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    nelis_line = next(line for line in rushes_tab.dialog_linking.dialog_lines if line.speaker == "NELI").line_index
    assert transcript_view.item(0, DIALOG_COLUMN).toolTip().endswith("Double-click: show it in the script")

    with qtbot.waitSignal(rushes_tab.script_line_requested) as line_request:
        transcript_view.itemActivated.emit(transcript_view.item(0, DIALOG_COLUMN))

    assert line_request.args == [nelis_line]
    with qtbot.assertNotEmitted(rushes_tab.script_line_requested):
        transcript_view.itemActivated.emit(transcript_view.item(1, DIALOG_COLUMN))  # "Vite !": not linked


def test_a_character_of_a_rush_shows_its_completeness_and_its_missing_dialogs(qtbot, tmp_path, fake_speech):
    """NELI has two dialogs in the script; the rush has a take of the first one only."""
    rushes_tab = _build_transcribed_tab(qtbot, tmp_path, fake_speech)
    script = LINKING_SCRIPT + [
        ScriptElement(ScriptElementType.CHARACTER, "NELI"),
        ScriptElement(ScriptElementType.DIALOG, "Tout le monde dehors, maintenant !"),
    ]
    rushes_tab.set_script(analyze_script_elements(script, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    characters_label = rushes_tab.blocks[0].characters_label
    qtbot.waitUntil(lambda: characters_label.get_speakers() == ["NELI"], timeout=5000)
    rushes_tab.blocks[0].completeness_button.click()
    assert characters_label.get_plain_text() == "NELI 50 %"

    with qtbot.waitSignal(characters_label.missing_dialogs_requested) as missing_request:
        characters_label.linkActivated.emit("0")
    missing_dialogs_dialog = rushes_tab.show_missing_dialogs(missing_request.args[0])
    qtbot.addWidget(missing_dialogs_dialog)

    assert missing_dialogs_dialog.windowTitle() == "NELI: 1 of 2 dialogs recorded (50 %)"
    assert missing_dialogs_dialog.dialogs_table.rowCount() == 1
    assert missing_dialogs_dialog.dialogs_table.item(0, 2).text() == "Tout le monde dehors, maintenant !"
    missing_line = missing_request.args[0].missing[0].line_index
    with qtbot.waitSignal(rushes_tab.script_line_requested) as line_request:
        missing_dialogs_dialog.dialogs_table.cellDoubleClicked.emit(0, 2)
    assert line_request.args == [missing_line]

    nelis_last_dialog = rushes_tab.dialog_linking.dialog_lines[-1]
    rushes_tab.blocks[0].transcript_panel.link_to(1, nelis_last_dialog)  # "Vite !" is in fact that dialog
    assert characters_label.get_plain_text() == "NELI 100 %"


def test_with_automatic_completeness_every_rush_shows_it_without_a_click(qtbot, tmp_path, fake_speech):
    rushes_tab, _transcript_view = _build_linked_tab(qtbot, tmp_path, fake_speech)  # "Par ici !" linked to NELI
    block = rushes_tab.blocks[0]
    assert not rushes_tab.automatic_completeness_action.isChecked()  # off by default
    assert rushes_tab.automatic_completeness_action.text() == "Analyse completeness automatically"

    rushes_tab.automatic_completeness_action.trigger()

    assert is_automatic_completeness_enabled()
    assert block.characters_label.get_plain_text() == "NELI 100 %"
    assert block.completeness_button.isHidden()
    rushes_tab.automatic_completeness_action.trigger()  # off again: the rush was not analysed on demand
    assert block.characters_label.get_plain_text() == "NELI"
    assert not block.completeness_button.isHidden()


SPLIT_TAKE_SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Tu viens avec moi sur la planète rouge ?"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Et maintenant ? Où va-t'on ?"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Il faut réparer le vaisseau avant demain."),
]
SPLIT_TAKE_LINES = (
    SubtitleSegment(0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
    SubtitleSegment(5.0, 8.4, "Et maintenant"),
    SubtitleSegment(9.1, 10.1, "Où est-ce qu'on va ?"),
    SubtitleSegment(13.0, 16.0, "Il faut réparer le vaisseau avant demain."),
)


def _build_split_take_tab(qtbot, tmp_path, lines=SPLIT_TAKE_LINES, script=SPLIT_TAKE_SCRIPT, characters=()):
    audio_path = _write_rush(tmp_path / "luc.wav", seconds=20.0)
    rushes_tab = _build_tab(qtbot, (str(audio_path),), (build_rush_transcript(audio_path, "fr", lines),))
    rushes_tab.show()
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)
    rushes_tab.set_project_characters(characters)
    rushes_tab.set_script(analyze_script_elements(script, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is not None, timeout=5000)
    qtbot.waitUntil(lambda: not rushes_tab.dialog_linking.is_running(), timeout=5000)
    return rushes_tab, rushes_tab.blocks[0].transcript_panel


def test_lines_that_seem_to_be_one_take_share_a_background_and_say_which_dialog(qtbot, tmp_path):
    _rushes_tab, panel = _build_split_take_tab(qtbot, tmp_path)
    transcript_view = panel.transcript_view

    tinted_rows = [
        row for row in range(4) if transcript_view.item(row, TEXT_COLUMN).background().style() != Qt.BrushStyle.NoBrush
    ]
    assert tinted_rows == [1, 2]
    assert (
        transcript_view.item(1, TEXT_COLUMN)
        .toolTip()
        .startswith("These lines seem to be one take of LUC: Et maintenant ? Où va-t'on ? (")
    )


def test_joined_lines_are_matched_at_once_without_linking_the_whole_rush_again(qtbot, tmp_path):
    rushes_tab, panel = _build_split_take_tab(qtbot, tmp_path)

    panel.join_with_next(1)

    joined_transcript = panel.get_shown_transcript()
    assert joined_transcript.segments[1].text == "Et maintenant Où est-ce qu'on va ?"
    assert joined_transcript.clip_marks[1].link is None  # reworded: the user links it (Link to a dialog…)
    assert not rushes_tab.dialog_linking.is_running()  # only the new clip was matched
    assert panel.transcript_view.item(1, TEXT_COLUMN).toolTip() == ""  # one line now: no background


def test_a_line_written_by_hand_is_linked_once_its_text_is_typed(qtbot, tmp_path):
    rushes_tab, panel = _build_split_take_tab(qtbot, tmp_path)
    row = panel.add_line(17.0, 19.0, rushes_tab.blocks[0].rush_path)

    panel.change_line_text(row, "Il faut réparer le vaisseau avant demain.")

    assert panel.get_shown_transcript().clip_marks[row].link.line_text == "Il faut réparer le vaisseau avant demain."


def test_a_clip_of_a_character_played_by_another_actor_is_an_outtake_that_says_why(qtbot, tmp_path):
    leias_lines = ("Je pilote, tu tires sur les chasseurs.", "Et maintenant, on rentre à la base.")
    script = SPLIT_TAKE_SCRIPT + [
        element
        for leias_line in leias_lines
        for element in (
            ScriptElement(ScriptElementType.CHARACTER, "LEIA"),
            ScriptElement(ScriptElementType.DIALOG, leias_line),
        )
    ]
    lines = (
        SPLIT_TAKE_LINES[:1]
        + SPLIT_TAKE_LINES[3:]
        + tuple(
            SubtitleSegment(17.0 + index * 3, 19.0 + index * 3, leias_line)
            for index, leias_line in enumerate(leias_lines)
        )
    )
    casting = (
        ProjectCharacter("c1", "Luc", script_names=("LUC",), actor_id="francois"),
        ProjectCharacter("c2", "Leia", script_names=("LEIA",), actor_id="pomme"),
    )

    _rushes_tab, panel = _build_split_take_tab(qtbot, tmp_path, lines, script, casting)

    kind_item = panel.transcript_view.item(2, KIND_COLUMN)  # both of Leia's dialogs: the counts would keep them
    assert kind_item.text() == "Outtake"
    assert kind_item.toolTip().startswith("Probably not a dialog of LEIA: LEIA is played by another actor")


def test_both_parts_of_a_split_line_are_matched_at_once_without_linking_the_whole_rush_again(qtbot, tmp_path):
    whole_take = SubtitleSegment(5.0, 10.1, "Et maintenant Où va-t'on ?")
    rushes_tab, panel = _build_split_take_tab(
        qtbot, tmp_path, SPLIT_TAKE_LINES[:1] + (whole_take,) + SPLIT_TAKE_LINES[3:]
    )
    panel.set_playhead_getter(lambda: 8.4)

    panel.split_at_playhead(1)

    split_transcript = panel.get_shown_transcript()
    assert [segment.text for segment in split_transcript.segments[1:3]] == ["Et maintenant Où", "va-t'on ?"]
    assert [marks.link.line_text for marks in split_transcript.clip_marks[1:3]] == ["Et maintenant ? Où va-t'on ?"] * 2
    assert not rushes_tab.dialog_linking.is_running()
