"""The parent of every audio block: its parts and wiring once, one block playing at a time in the whole app."""

import numpy
import soundfile

from easy_saga.audio.waveform_peaks import compute_waveform_peaks
from easy_saga.ui.common.audio_block import AudioBlock, get_waveform_cache_folder


class _ClipLikeBlock(AudioBlock):
    """A block changing a hook, as a clip does."""

    def __init__(self) -> None:
        super().__init__(80)
        self.whole_asked = 0

    def show_whole(self) -> None:
        self.whole_asked += 1


def _shown_block(qtbot, tmp_path, block_class=AudioBlock, name="sound.wav"):
    audio_path = tmp_path / name
    soundfile.write(str(audio_path), numpy.zeros(8000, dtype="float32"), 8000)
    block = block_class(80) if block_class is AudioBlock else block_class()
    qtbot.addWidget(block)
    block.show_audio(audio_path, compute_waveform_peaks(audio_path), 1.0)
    return block


def test_a_block_has_the_shared_parts_hidden_until_a_file_is_shown(qtbot, tmp_path):
    block = AudioBlock(80)
    qtbot.addWidget(block)
    assert not block.is_loaded() and block.waveform_view.isHidden() and block.transport_bar.isHidden()
    block = _shown_block(qtbot, tmp_path)
    assert block.is_loaded() and not block.waveform_view.isHidden()
    assert block.transport_bar.time_code_field.text() == "00:00:00.000"


def test_the_controller_calls_the_hooks_a_block_changes(qtbot, tmp_path):
    block = _shown_block(qtbot, tmp_path, _ClipLikeBlock)
    with qtbot.waitSignal(block.activated):
        block.transport_bar.fit_button.click()
    assert block.whole_asked == 1


def test_one_block_plays_at_a_time_in_the_whole_app(qtbot, tmp_path):
    first_block = _shown_block(qtbot, tmp_path, name="first.wav")
    second_block = _shown_block(qtbot, tmp_path, name="second.wav")
    paused = []
    first_block.pause = lambda: paused.append("first")
    second_block.pause = lambda: paused.append("second")
    with qtbot.waitSignal(second_block.playback_started):
        second_block.on_playing_changed(True)
    assert "first" in paused and "second" not in paused


def test_the_waveforms_are_cached_in_the_apps_cache_folder():
    assert get_waveform_cache_folder().name == "waveforms"


def test_space_plays_the_block_used_last_in_its_tab(qtbot, tmp_path):
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from easy_saga.ui.common.audio_block import find_block_to_play, install_space_to_play

    tab = QWidget()
    qtbot.addWidget(tab)
    tab_layout = QVBoxLayout(tab)
    first_block = _shown_block(qtbot, tmp_path, name="first.wav")
    second_block = _shown_block(qtbot, tmp_path, name="second.wav")
    for block in (first_block, second_block):
        tab_layout.addWidget(block)
    install_space_to_play(tab)
    assert find_block_to_play(tab) is first_block  # nothing used yet: the first one

    second_block.transport_bar.zoom_in_button.click()  # using a block makes it the one Space plays
    assert find_block_to_play(tab) is second_block
