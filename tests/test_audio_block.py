"""The parent of every audio block: its parts and wiring once, one block playing at a time in the whole app."""

import numpy
import soundfile
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QLineEdit, QTableWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from easy_saga.audio.waveform_peaks import compute_waveform_peaks
from easy_saga.ui.common.audio_block import (
    JUMP_IN_PERCENT,
    AudioBlock,
    find_block_to_jump,
    install_arrows_to_jump,
    install_space_to_play,
    save_jump_unit,
    save_jump_value,
)


class _ClipLikeBlock(AudioBlock):
    """A block changing a hook, as a clip does."""

    def __init__(self) -> None:
        super().__init__(80)
        self.whole_asked = 0

    def show_whole(self) -> None:
        self.whole_asked += 1


def _shown_block(qtbot, tmp_path, block_class=AudioBlock, name="sound.wav", seconds=1):
    audio_path = tmp_path / name
    soundfile.write(str(audio_path), numpy.zeros(8000 * seconds, dtype="float32"), 8000)
    block = block_class(80) if block_class is AudioBlock else block_class()
    qtbot.addWidget(block)
    block.show_audio(audio_path, compute_waveform_peaks(audio_path), float(seconds))
    return block


def _tab_with_blocks(qtbot, tmp_path, *extra_widgets, is_shown=True):
    """A tab with Space and the arrows, two 20 s blocks, then the extra widgets; shown and active."""
    tab = QWidget()
    qtbot.addWidget(tab)
    tab_layout = QVBoxLayout(tab)
    blocks = [_shown_block(qtbot, tmp_path, name=f"{name}.wav", seconds=20) for name in ("first", "second")]
    for widget in (*blocks, *extra_widgets):
        tab_layout.addWidget(widget)
    install_space_to_play(tab)
    if not is_shown:
        return tab, blocks
    tab.show()
    with qtbot.waitActive(tab):
        tab.activateWindow()
    return tab, blocks


def _press(qtbot, widget, key) -> None:
    widget.setFocus()
    qtbot.keyClick(widget, key)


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


def test_the_arrows_jump_five_seconds_inside_the_sound(qtbot, tmp_path):
    tab, (first_block, _second_block) = _tab_with_blocks(qtbot, tmp_path)
    first_block.transport_bar.zoom_in_button.click()  # selected
    _press(qtbot, first_block.waveform_view, Qt.Key.Key_Right)
    assert first_block.playback.get_position_seconds() == 5.0
    _press(qtbot, first_block.waveform_view, Qt.Key.Key_Left)
    _press(qtbot, first_block.waveform_view, Qt.Key.Key_Left)
    assert first_block.playback.get_position_seconds() == 0.0  # never before the start
    for _press_count in range(5):
        _press(qtbot, first_block.waveform_view, Qt.Key.Key_Right)
    assert first_block.playback.get_position_seconds() == 20.0  # never past the end


def test_the_arrows_jump_a_percentage_of_the_sound(qtbot, tmp_path):
    save_jump_unit(JUMP_IN_PERCENT)
    save_jump_value(JUMP_IN_PERCENT, 10)
    _tab, (first_block, _second_block) = _tab_with_blocks(qtbot, tmp_path)
    first_block.jump(1)
    assert first_block.playback.get_position_seconds() == 2.0  # 10 % of 20 s


def test_the_block_playing_jumps_else_the_one_used_last_else_none(qtbot, tmp_path):
    tab, (first_block, second_block) = _tab_with_blocks(qtbot, tmp_path, is_shown=False)
    assert find_block_to_jump(tab) is None  # nothing used yet: the arrows do nothing
    tab.show()
    second_block.transport_bar.zoom_in_button.click()
    assert find_block_to_jump(tab) is second_block
    first_block.playback.is_playing = lambda: True
    assert find_block_to_jump(tab) is first_block  # the one playing, even if another was used last


def test_the_focus_in_a_block_s_part_or_a_linked_area_selects_the_block(qtbot, tmp_path):
    subtitle_table = QTreeWidget()
    tab, (first_block, second_block) = _tab_with_blocks(qtbot, tmp_path, subtitle_table)
    own_part = QLineEdit()
    second_block.add_below(own_part)  # as a rush's SRT
    own_part.setFocus()
    qtbot.waitUntil(lambda: find_block_to_jump(tab) is second_block)
    first_block.link_area(subtitle_table)  # as Finish's subtitles
    subtitle_table.setFocus()
    qtbot.waitUntil(lambda: find_block_to_jump(tab) is first_block)


def test_a_click_on_a_card_selects_it(qtbot, tmp_path):
    tab, (_first_block, second_block) = _tab_with_blocks(qtbot, tmp_path)
    qtbot.mouseClick(second_block, Qt.MouseButton.LeftButton)
    assert find_block_to_jump(tab) is second_block


def test_a_text_being_typed_and_a_tree_of_no_block_keep_their_arrows(qtbot, tmp_path):
    text_field = QLineEdit("abc")
    tree = QTreeWidget()
    parent_item = QTreeWidgetItem(tree, ["Dialogs"])
    QTreeWidgetItem(parent_item, ["Joe"])
    tab, (first_block, _second_block) = _tab_with_blocks(qtbot, tmp_path, text_field, tree)
    first_block.transport_bar.zoom_in_button.click()
    text_field.setCursorPosition(0)
    _press(qtbot, text_field, Qt.Key.Key_Right)
    assert text_field.cursorPosition() == 1 and first_block.playback.get_position_seconds() == 0.0
    tree.setCurrentItem(parent_item)
    _press(qtbot, tree, Qt.Key.Key_Right)
    assert parent_item.isExpanded() and first_block.playback.get_position_seconds() == 0.0


def test_a_table_inside_a_block_jumps(qtbot, tmp_path):
    tab, (first_block, _second_block) = _tab_with_blocks(qtbot, tmp_path)
    own_table = QTreeWidget()
    QTreeWidgetItem(own_table, ["line 1"])
    first_block.add_below(own_table)
    _press(qtbot, own_table, Qt.Key.Key_Right)
    assert first_block.playback.get_position_seconds() == 5.0


def test_the_arrows_alone_leave_space_to_a_linked_table(qtbot, tmp_path):
    """As Finish ▸ SRT Analysis: Space checks the table's rows, the arrows move in the player the table is linked to."""
    page = QWidget()
    qtbot.addWidget(page)
    page_layout = QVBoxLayout(page)
    player = _shown_block(qtbot, tmp_path, seconds=20)
    subtitle_table = QTableWidget(2, 2)
    for widget in (player, subtitle_table):
        page_layout.addWidget(widget)
    checked_rows = []
    space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), subtitle_table)
    space_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
    space_shortcut.activated.connect(lambda: checked_rows.append("checked"))
    install_arrows_to_jump(page)
    player.link_area(subtitle_table)
    page.show()
    with qtbot.waitActive(page):
        page.activateWindow()

    _press(qtbot, subtitle_table, Qt.Key.Key_Space)
    _press(qtbot, subtitle_table, Qt.Key.Key_Right)

    assert checked_rows == ["checked"]
    assert player.playback.get_position_seconds() == 5.0
