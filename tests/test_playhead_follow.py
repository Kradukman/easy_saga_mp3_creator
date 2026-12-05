"""Script ▸ Script follows Reaper's playhead: the bar, its message, the lines highlighted, the project read again."""

import os

from PySide6.QtNetwork import QHostAddress, QUdpSocket
from PySide6.QtWidgets import QMenu

from easy_saga.core.reaper.reaper_osc import decode_osc_packet
from easy_saga.ui.common.reaper.reaper_osc_listener import save_osc_port, save_reaper_listen_port
from easy_saga.ui.common.reaper.reaper_settings import save_is_playhead_followed
from script_tab_fixtures import _open_script_with_scenes

# The script's lines (script_tab_fixtures): 1 "Tyfus - Bien dormi.", 2-3 two dialogs, 4 "[Bruitage de porte]",
# 6 "SEQUENCE 02", 7-66 one dialog of Thuna ("Réplique 0." … "Réplique 59.").


def _project_text(clips: list[tuple[float, float, str]]) -> str:
    """A Reaper project with one heard track holding these clips (position, length, name)."""
    item_lines = [
        line
        for position, length, name in clips
        for line in (
            "    <ITEM",
            f"      POSITION {position}",
            f"      LENGTH {length}",
            f'      NAME "{name}"',
            "      <SOURCE WAVE",
            '        FILE "/rushes/thuna.wav"',
            "      >",
            "    >",
        )
    ]
    return "\n".join(['<REAPER_PROJECT 0.1 "7.0" 0', "  <TRACK", '    NAME "Voices"', *item_lines, "  >", ">"])


def _use_a_free_port() -> None:
    """Never Reaper's real port: the user's Reaper may be sending to it."""
    probe = QUdpSocket()
    probe.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    save_osc_port(probe.localPort())
    probe.close()


def _follow(qtbot, tmp_path, clips):
    _use_a_free_port()
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    project_path = tmp_path / "episode.rpp"
    project_path.write_text(_project_text(clips), encoding="utf-8")
    playhead_follow = script_tab.playhead_follow
    playhead_follow.set_sources(str(project_path), lambda: (str(project_path),), tuple)
    save_is_playhead_followed(True)
    return script_tab, playhead_follow, project_path


def _highlighted_lines(script_tab) -> list[int]:
    return [selection.cursor.blockNumber() for selection in script_tab.script_text_view.extraSelections()]


def test_while_following_is_off_there_is_no_bar_and_no_highlight(qtbot, tmp_path):
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    playhead_follow = script_tab.playhead_follow

    playhead_follow.show_time(10.5)

    assert playhead_follow.bar.isHidden()
    assert _highlighted_lines(script_tab) == []


def test_with_nothing_from_reaper_the_bar_says_so_and_its_click_asks_for_the_reaper_settings(qtbot, tmp_path):
    _use_a_free_port()
    script_tab = _open_script_with_scenes(qtbot, tmp_path)
    playhead_follow = script_tab.playhead_follow
    save_is_playhead_followed(True)

    assert not playhead_follow.bar.isHidden()
    assert playhead_follow.message_button.text() == "Nothing comes from Reaper yet: set up its OSC (click)"
    with qtbot.waitSignal(playhead_follow.reaper_settings_requested):
        playhead_follow.message_button.click()
    assert [
        playhead_follow.project_combo.itemText(index) for index in range(playhead_follow.project_combo.count())
    ] == ["Choose the project…", "Browse…"]


def test_the_dialog_reaper_plays_is_highlighted_and_between_two_dialogs_the_sound(qtbot, tmp_path):
    script_tab, playhead_follow, _project_path = _follow(
        qtbot, tmp_path, [(10, 2, "Good: Bien dormi."), (20, 2, "Good: Réplique 0.")]
    )
    assert playhead_follow.project_combo.currentText() == "episode.rpp"

    playhead_follow.show_time(10.5)
    assert _highlighted_lines(script_tab) == [1]

    playhead_follow.show_time(15.0)
    assert _highlighted_lines(script_tab) == [4]  # the sound between the two dialogs, not the dialogs between

    save_is_playhead_followed(False)
    assert _highlighted_lines(script_tab) == []


def test_the_project_is_read_again_when_reaper_saves_it(qtbot, tmp_path):
    script_tab, playhead_follow, project_path = _follow(qtbot, tmp_path, [(10, 2, "Good: Bien dormi.")])

    project_path.write_text(_project_text([(30, 2, "Good: Bien dormi.")]), encoding="utf-8")

    def is_clip_moved() -> bool:
        playhead_follow.show_time(31.0)
        return _highlighted_lines(script_tab) == [1]

    qtbot.waitUntil(is_clip_moved, timeout=5000)


def test_a_copy_reaper_autosaved_in_backups_is_read_when_newer_than_the_project(qtbot, tmp_path):
    (tmp_path / "Backups").mkdir()
    script_tab, playhead_follow, project_path = _follow(qtbot, tmp_path, [(10, 2, "Good: Bien dormi.")])
    copy_path = tmp_path / "Backups" / "episode-2026-12-05_103000.rpp-bak"

    copy_path.write_text(_project_text([(40, 2, "Good: Bien dormi.")]), encoding="utf-8")  # moved, not saved yet
    newer = project_path.stat().st_mtime + 60
    os.utime(copy_path, (newer, newer))

    def is_copy_read() -> bool:
        playhead_follow.show_time(41.0)
        return _highlighted_lines(script_tab) == [1]

    qtbot.waitUntil(is_copy_read, timeout=5000)  # the Backups folder is watched
    assert "episode-2026-12-05_103000.rpp-bak" in playhead_follow.project_combo.toolTip()


def test_the_view_follows_the_playhead_unless_the_user_just_scrolled(qtbot, tmp_path):
    script_tab, playhead_follow, _project_path = _follow(qtbot, tmp_path, [(10, 2, "Good: Bien dormi.")])
    script_tab.show()
    scroll_bar = script_tab.script_text_view.verticalScrollBar()
    scroll_bar.setValue(scroll_bar.maximum())  # the script's end in view, the dialog played out of it

    playhead_follow.show_time(10.5)
    assert scroll_bar.value() < scroll_bar.maximum()

    scroll_bar.setValue(scroll_bar.maximum())
    scroll_bar.sliderMoved.emit(scroll_bar.maximum())  # the user scrolls
    playhead_follow.show_time(11.0)
    assert scroll_bar.value() == scroll_bar.maximum()


def _go_action(menu: QMenu):
    return next(action for action in menu.actions() if action.text() == "Go to the dialog in Reaper")


def test_go_to_the_dialog_moves_reapers_playhead_to_its_clip(qtbot, tmp_path):
    receiver = QUdpSocket()
    receiver.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    save_reaper_listen_port(receiver.localPort())
    script_tab, _playhead_follow, _project_path = _follow(qtbot, tmp_path, [(10, 2, "Good: Bien dormi.")])
    menu = QMenu()

    script_tab.context_menus.add_actions_at_line(menu, 1, 0)  # right-click on "Tyfus - Bien dormi."
    go_action = _go_action(menu)
    assert go_action.isEnabled()
    go_action.trigger()

    qtbot.waitUntil(receiver.hasPendingDatagrams)
    assert decode_osc_packet(bytes(receiver.receiveDatagram().data())) == [("/time", [10.0])]
    receiver.close()


def test_go_to_the_dialog_says_why_it_cannot(qtbot, tmp_path):
    script_tab, playhead_follow, _project_path = _follow(qtbot, tmp_path, [(10, 2, "Good: Bien dormi.")])

    reasons = {}
    for line_index in (6, 7):  # the scene heading "SEQUENCE 02"; Thuna's dialog, with no clip in the project
        menu = QMenu()
        playhead_follow.add_go_to_dialog_action(menu, line_index)
        reasons[line_index] = (_go_action(menu).isEnabled(), _go_action(menu).toolTip())
    playhead_follow.followed_path = ""
    menu = QMenu()
    playhead_follow.add_go_to_dialog_action(menu, 1)

    assert reasons == {
        6: (False, "Not a dialog"),
        7: (False, "This dialog has no heard clip in the Reaper project"),
    }
    assert not _go_action(menu).isEnabled() and "Choose the Reaper project" in _go_action(menu).toolTip()
