"""Reaper's playhead, heard live: the OSC messages Reaper sends to this computer (`core/reaper/reaper_osc.py`).

Reaper sends them once the user adds an OSC device in its Preferences ▸ Control/OSC/web, sending to 127.0.0.1 on the
port of Settings ▸ Reaper (9000 at first). One listener for the whole app (`get_osc_listener`): it listens while
Settings ▸ Reaper's "Follow the script" is on (`follow_setting`, called again at each change of the setting); `start()`
opens the port, `stop()` closes it. `time_changed` gives the playhead (seconds), `playing_changed` whether Reaper plays;
`is_receiving` says Reaper's messages arrived since it started; `port_error` says the port could not be opened (taken
by another program). `receiving_changed` is told when either changes.

The other way: `send_playhead(seconds)` moves Reaper's playhead, sending `/time <seconds>` to the port Reaper's OSC
device listens on (its "local listen port", 8000 at first: `read_reaper_listen_port`), through the listener's socket
when it listens, else a socket of its own; it needs neither the listening nor Settings ▸ Reaper's "Follow the script".
"""

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtNetwork import QHostAddress, QUdpSocket

from easy_saga.core.reaper.reaper_osc import decode_osc_packet, encode_osc_message
from easy_saga.ui.common.reaper.reaper_settings import get_reaper_settings_notifier, read_is_playhead_followed

REAPER_OSC_PORT_SETTING = "reaper/osc_port"
DEFAULT_OSC_PORT = 9000
REAPER_LISTEN_PORT_SETTING = "reaper/osc_reaper_port"
DEFAULT_REAPER_LISTEN_PORT = 8000
_PLAYHEAD_ADDRESS = "/time"


def read_osc_port() -> int:
    """The saved port the app listens on for Reaper's messages."""
    return QSettings().value(REAPER_OSC_PORT_SETTING, DEFAULT_OSC_PORT, int)


def save_osc_port(port: int) -> None:
    """Save the port the app listens on for Reaper's messages."""
    QSettings().setValue(REAPER_OSC_PORT_SETTING, port)


def read_reaper_listen_port() -> int:
    """The port Reaper's OSC device listens on: where the playhead is sent to move it."""
    return QSettings().value(REAPER_LISTEN_PORT_SETTING, DEFAULT_REAPER_LISTEN_PORT, int)


def save_reaper_listen_port(port: int) -> None:
    """Save the port Reaper listens on, where the app sends its playhead moves."""
    QSettings().setValue(REAPER_LISTEN_PORT_SETTING, port)


class ReaperOscListener(QObject):
    """The UDP port Reaper sends its OSC messages to, and what they say."""

    time_changed = Signal(float)  # the playhead, in seconds
    playing_changed = Signal(bool)
    receiving_changed = Signal()  # is_receiving or port_error changed

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._socket: QUdpSocket | None = None
        self.is_receiving = False
        self.port_error = ""

    @property
    def is_listening(self) -> bool:
        """True while the port is open."""
        return self._socket is not None

    def follow_setting(self) -> None:
        """Listen while Script follows Reaper's playhead, else not."""
        if not read_is_playhead_followed():
            self.stop()
        elif not self.is_listening:
            self.start()

    def start(self, port: int | None = None) -> None:
        """Open the port (the setting's when None); again on another port if it changed."""
        self.stop()
        chosen_port = port if port is not None else read_osc_port()
        udp_socket = QUdpSocket(self)
        if not udp_socket.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), chosen_port):
            self.port_error = udp_socket.errorString()
            udp_socket.deleteLater()
            self.receiving_changed.emit()
            return
        udp_socket.readyRead.connect(self._read_datagrams)
        self._socket = udp_socket
        self.port_error = ""
        self.receiving_changed.emit()

    def stop(self) -> None:
        """Close the port; `receiving_changed` when something was being received."""
        if self._socket is not None:
            self._socket.close()
            self._socket.deleteLater()
            self._socket = None
        was_receiving = self.is_receiving
        self.is_receiving = False
        if was_receiving:
            self.receiving_changed.emit()

    def send_playhead(self, seconds: float) -> None:
        """Move Reaper's playhead to `seconds` (`/time`, to the port Reaper listens on)."""
        datagram = encode_osc_message(_PLAYHEAD_ADDRESS, float(seconds))
        sending_socket = self._socket if self._socket is not None else QUdpSocket(self)
        sending_socket.writeDatagram(
            datagram, QHostAddress(QHostAddress.SpecialAddress.LocalHost), read_reaper_listen_port()
        )
        if sending_socket is not self._socket:
            sending_socket.deleteLater()

    def _read_datagrams(self) -> None:
        while self._socket is not None and self._socket.hasPendingDatagrams():
            datagram = self._socket.receiveDatagram()
            for address, values in decode_osc_packet(bytes(datagram.data())):
                self._on_message(address, values)

    def _on_message(self, address: str, values: list) -> None:
        if not self.is_receiving:
            self.is_receiving = True
            self.receiving_changed.emit()
        if address == "/time" and values:
            self.time_changed.emit(float(values[0]))
        elif address == "/play" and values:
            self.playing_changed.emit(bool(values[0]))


_listener: ReaperOscListener | None = None


def get_osc_listener() -> ReaperOscListener:
    """The app's one listener (created on first use; it listens once started)."""
    global _listener
    if _listener is None:
        _listener = ReaperOscListener()
        get_reaper_settings_notifier().changed.connect(_listener.follow_setting)
    return _listener
