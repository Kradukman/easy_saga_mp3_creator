"""A focused waveform's keys and what a screen reader hears from it (EN 301 549; see the expert-accessibility skill)."""

import numpy
import pytest
import soundfile
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAccessible, QKeyEvent
from PySide6.QtWidgets import QApplication

from easy_saga.audio.waveform_peaks import compute_waveform_peaks
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.rushes.rush_gain import get_gain_db_at
from easy_saga.ui.common import audio_block
from easy_saga.ui.common.audio_block import (
    JUMP_IN_SECONDS,
    AudioBlock,
    install_space_to_play,
    save_jump_unit,
    save_jump_value,
)
from easy_saga.ui.common.keyboard_context_menu import open_focused_context_menu

_SECONDS = 20


@pytest.fixture
def announcements(monkeypatch):
    """The texts announced to the screen reader."""
    said = []

    def remember(event):
        if hasattr(event, "message"):
            said.append(event.message())

    monkeypatch.setattr(QAccessible, "updateAccessibility", remember)
    return said


@pytest.fixture
def block(qtbot, tmp_path):
    """A shown 20 s block whose arrows jump 2 s, its waveform focused."""
    save_jump_unit(JUMP_IN_SECONDS)
    save_jump_value(JUMP_IN_SECONDS, 2.0)
    audio_path = tmp_path / "rush_01.wav"
    soundfile.write(str(audio_path), numpy.zeros(8000 * _SECONDS, dtype="float32"), 8000)
    audio_block = AudioBlock(80)
    qtbot.addWidget(audio_block)
    audio_block.show_audio(audio_path, compute_waveform_peaks(audio_path), float(_SECONDS))
    install_space_to_play(audio_block)
    audio_block.show()
    with qtbot.waitActive(audio_block):
        audio_block.activateWindow()
    audio_block.waveform_view.setFocus()
    return audio_block


def _press(qtbot, block, key, modifiers=Qt.KeyboardModifier.NoModifier):
    qtbot.keyClick(block.waveform_view, key, modifiers)


def test_the_waveform_has_a_name_and_a_description(block):
    waveform_view = block.waveform_view

    assert waveform_view.accessibleName() == "Waveform of rush_01.wav"
    assert "Playhead 00:00:00.000 of 00:00:20.000." in waveform_view.accessibleDescription()
    assert "Shift+F10" in waveform_view.accessibleDescription()


def test_shift_and_the_arrows_select_from_the_playhead(qtbot, block, announcements):
    block.playback.seek(4.0)

    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)

    assert block.waveform_view.get_selection() == pytest.approx((4.0, 8.0))
    assert announcements[-1] == "Selection 00:00:04.000 to 00:00:08.000"
    assert "Selection 00:00:04.000 to 00:00:08.000." in block.waveform_view.accessibleDescription()


def test_shift_and_the_left_arrow_shrink_the_selection_back(qtbot, block):
    block.playback.seek(4.0)
    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)

    _press(qtbot, block, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)

    assert block.waveform_view.get_selection() == pytest.approx((4.0, 6.0))


def test_escape_clears_the_selection_and_says_it(qtbot, block, announcements):
    block.playback.seek(4.0)
    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)

    _press(qtbot, block, Qt.Key.Key_Escape)

    assert block.waveform_view.get_selection() is None
    assert announcements[-1] == "No selection"


def test_up_and_down_change_the_volume_of_the_selection(qtbot, block, announcements):
    block.playback.seek(4.0)
    _press(qtbot, block, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    step_db = get_configuration().rushes.volume.keyboard_step_db

    _press(qtbot, block, Qt.Key.Key_Up)
    _press(qtbot, block, Qt.Key.Key_Up)

    assert get_gain_db_at(block.volume.rush_gain, 5.0) == pytest.approx(2 * step_db)
    assert get_gain_db_at(block.volume.rush_gain, 10.0) == 0.0
    assert announcements[-1] == f"Volume of the selection: {2 * step_db:+.1f} dB"


def test_down_changes_the_volume_of_the_whole_file_without_a_selection(qtbot, block):
    _press(qtbot, block, Qt.Key.Key_Down)

    step_db = get_configuration().rushes.volume.keyboard_step_db
    assert get_gain_db_at(block.volume.rush_gain, 15.0) == pytest.approx(-step_db)
    assert "Passages with a volume change: 1." in block.waveform_view.accessibleDescription()


def test_brackets_move_the_clip_edges_to_the_playhead(qtbot, block, announcements):
    waveform_view = block.waveform_view
    waveform_view.show_clip(5.0, 10.0)
    dropped_edges = []
    waveform_view.clip_edges_changed.connect(lambda start, end: dropped_edges.append((start, end)))
    waveform_view.set_playhead(6.0, is_playing=False)

    _press(qtbot, block, Qt.Key.Key_BracketLeft)

    assert dropped_edges == [pytest.approx((6.0, 10.0))]
    assert announcements[-1] == "Clip 00:00:06.000 to 00:00:10.000"
    assert "[ and ]" in waveform_view.accessibleDescription()


def test_a_clip_start_after_its_end_is_refused(qtbot, block, announcements):
    waveform_view = block.waveform_view
    waveform_view.show_clip(5.0, 10.0)
    waveform_view.set_playhead(12.0, is_playing=False)

    _press(qtbot, block, Qt.Key.Key_BracketLeft)

    assert waveform_view.get_clip_band() == pytest.approx((5.0, 10.0))
    assert announcements[-1] == "The clip's start must stay before its end"


def test_home_and_end_go_to_the_start_and_the_end(qtbot, block):
    sought = []
    block.waveform_view.seek_requested.connect(sought.append)

    _press(qtbot, block, Qt.Key.Key_End)
    _press(qtbot, block, Qt.Key.Key_Home)

    assert sought == [pytest.approx(_SECONDS), 0.0]


def test_minus_plus_and_zero_zoom(qtbot, block, announcements):
    waveform_view = block.waveform_view

    _press(qtbot, block, Qt.Key.Key_Plus)
    zoomed_start, zoomed_end = waveform_view.get_visible_time_range()
    _press(qtbot, block, Qt.Key.Key_0)

    assert zoomed_end - zoomed_start < _SECONDS / 1.5
    assert waveform_view.get_visible_time_range() == pytest.approx((0.0, _SECONDS))
    assert announcements[-1] == "Shown: 00:00:00.000 to 00:00:20.000"


def test_ctrl_keys_are_left_to_the_app(block):
    key_event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier)
    QApplication.sendEvent(block.waveform_view, key_event)

    assert block.waveform_view.get_visible_time_range() == pytest.approx((0.0, _SECONDS))


def test_shift_f10_opens_the_waveform_menu(block, monkeypatch):
    shown_menus = []
    monkeypatch.setattr(audio_block, "show_menu", lambda menu, position: shown_menus.append(menu))

    open_focused_context_menu()

    assert len(shown_menus) == 1
