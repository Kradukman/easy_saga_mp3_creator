"""Settings ▸ Reaper: the OSC steps, port and status; following the script and its color; Reaper's folder."""

from PySide6.QtNetwork import QHostAddress, QUdpSocket

from easy_saga.ui.application.reaper_settings_page import ReaperSettingsPage
from easy_saga.ui.common.reaper.reaper_osc_listener import get_osc_listener, read_osc_port
from easy_saga.ui.common.reaper.reaper_settings import (
    get_reaper_settings_notifier,
    read_is_playhead_followed,
    read_playhead_color,
)
from easy_saga.ui.common.theme.active_theme import current_tokens


def _free_port() -> int:
    probe = QUdpSocket()
    probe.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    port = probe.localPort()
    probe.close()
    return port


def _build_page(qtbot) -> ReaperSettingsPage:
    page = ReaperSettingsPage()
    qtbot.addWidget(page)
    return page


def test_following_is_off_at_first_and_turning_it_on_listens_on_the_port(qtbot):
    page = _build_page(qtbot)
    page.port_spin_box.setValue(_free_port())
    assert not page.follow_check_box.isChecked() and not get_osc_listener().is_listening
    assert "Not listening" in page.status_label.text()

    with qtbot.waitSignal(get_reaper_settings_notifier().changed):
        page.follow_check_box.setChecked(True)

    assert read_is_playhead_followed() and get_osc_listener().is_listening
    assert f"Listening on port {read_osc_port()}" in page.status_label.text()
    page.follow_check_box.setChecked(False)
    assert not get_osc_listener().is_listening


def test_a_taken_port_is_said(qtbot):
    taker = QUdpSocket()
    taker.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    page = _build_page(qtbot)
    page.port_spin_box.setValue(taker.localPort())

    page.follow_check_box.setChecked(True)

    assert "can't be opened" in page.status_label.text()
    taker.close()


def test_the_highlight_color_is_the_themes_until_chosen(qtbot):
    page = _build_page(qtbot)
    assert read_playhead_color() == current_tokens().warning

    page.color_swatch.color_menu.color_chosen.emit("#123456")

    assert read_playhead_color() == "#123456"
