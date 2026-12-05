"""The app's OSC port: Reaper's datagrams become the playhead and play/stop; a taken port is said."""

from PySide6.QtNetwork import QHostAddress, QUdpSocket

from easy_saga.core.reaper.reaper_osc import decode_osc_packet
from easy_saga.ui.common.reaper.reaper_osc_listener import ReaperOscListener, save_reaper_listen_port
from osc_fixtures import build_osc_message


def _free_port() -> int:
    probe = QUdpSocket()
    probe.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    port = probe.localPort()
    probe.close()
    return port


def _send(port: int, datagram: bytes) -> None:
    sender = QUdpSocket()
    sender.writeDatagram(datagram, QHostAddress(QHostAddress.SpecialAddress.LocalHost), port)


def test_reapers_messages_give_the_playhead_and_play_state(qtbot):
    listener = ReaperOscListener()
    port = _free_port()
    listener.start(port)
    times, playing = [], []
    listener.time_changed.connect(times.append)
    listener.playing_changed.connect(playing.append)
    assert listener.is_listening and not listener.is_receiving

    with qtbot.waitSignal(listener.receiving_changed):
        _send(port, build_osc_message("/play", 1))
    _send(port, build_osc_message("/time", 4.5))
    qtbot.waitUntil(lambda: times == [4.5])

    assert playing == [True] and listener.is_receiving
    listener.stop()
    assert not listener.is_listening and not listener.is_receiving


def test_a_port_taken_by_another_program_is_said(qtbot):
    taker = QUdpSocket()
    taker.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    listener = ReaperOscListener()

    listener.start(taker.localPort())

    assert not listener.is_listening and listener.port_error
    taker.close()


def test_the_playhead_is_sent_to_the_port_reaper_listens_on(qtbot):
    receiver = QUdpSocket()
    receiver.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0)
    save_reaper_listen_port(receiver.localPort())
    listener = ReaperOscListener()  # not listening: a socket of its own

    listener.send_playhead(12.5)

    qtbot.waitUntil(receiver.hasPendingDatagrams)
    assert decode_osc_packet(bytes(receiver.receiveDatagram().data())) == [("/time", [12.5])]
    receiver.close()
