"""The parent of every audio block of the app: a card that shows and plays one audio file.

Every block (a rush, a clip of a rush, a sound of the library, a recommended sound) inherits `AudioBlock`, which
holds what they all have, once:
- the parts: the waveform (`waveform_view.py`), the controller (`transport_bar.py`), the playback
  (`audio_playback.py`) and the volume drawn on the waveform (`audio_volume.py`: drag up or down, "Volume changed",
  reset from the waveform's right-click menu); a header row the block fills (`header_layout`), and `add_below` for its
  own parts (a transcript, a text…);
- the wiring: the playhead follows the playback, a click on the waveform seeks, Play / Stop / Zoom / Whole file /
  a typed time code act, `activated` (Space then plays this block) and `playback_started`;
- **one block plays at a time in the whole app**: a block that starts playing pauses every other one;
- **Space plays or pauses the last block used** in a tab or window (`install_space_to_play`, or its first block);
- the waveforms come from the cache when the file did not change (`get_waveform_cache_folder`).
A block changes what differs through hooks: `on_position` (a clip stops at its end), `toggle_play_pause`, `stop`,
`show_whole`, `go_to_time`, `build_waveform_menu`, `on_playing_changed`.

Adding a feature to an audio block: if every block would want it (playback, waveform, controller, volume, keyboard),
it goes here; if only one kind of audio needs it (a transcript, a clip's edges, a take's kind, tags), in that block.
"""

import weakref
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QHideEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget
from shiboken6 import isValid

from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.ui.common.app_folders import get_app_cache_folder
from easy_saga.ui.common.audio_playback import AudioPlayback
from easy_saga.ui.common.audio_volume import AudioVolume
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.docking.dock_host import AreaHome
from easy_saga.ui.common.docking.dockable_area import is_logically_inside, iterate_logical_ancestors
from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, SPACING_S
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.common.transport_bar import TransportBar
from easy_saga.ui.common.waveform_view import WaveformView

_WAVEFORM_CACHE_FOLDER_NAME = "waveforms"
_SPACE_SHORTCUT_NAME = "space_to_play"
_live_blocks: "weakref.WeakSet[AudioBlock]" = weakref.WeakSet()  # one plays at a time
_last_used_blocks: "list[weakref.ref[AudioBlock]]" = []  # the last one first (Space plays it)


def get_waveform_cache_folder() -> Path:
    """Where the waveforms are saved once computed (this computer's cache folder)."""
    return get_app_cache_folder() / _WAVEFORM_CACHE_FOLDER_NAME


def install_space_to_play(owner: QWidget) -> QShortcut:
    """Space, anywhere in `owner` (a tab, a window), plays or pauses the audio block of `owner` used last (clicked,
    played, sought), else its first block that is shown and loaded."""
    space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), owner)
    space_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    space_shortcut.setObjectName(_SPACE_SHORTCUT_NAME)
    space_shortcut.activated.connect(lambda: _toggle_block_of(_find_focused_owner() or owner))
    # An area docked in a tab that has Space too: the focus says which one is meant.
    space_shortcut.activatedAmbiguously.connect(space_shortcut.activated)
    return space_shortcut


def find_block_to_play(owner: QWidget) -> "AudioBlock | None":
    """The block Space acts on in `owner`: the one used last there, else the first one shown and loaded."""
    for block_reference in _last_used_blocks:
        block = block_reference()
        if block is not None and isValid(block) and is_logically_inside(block, owner) and _is_shown_in(block, owner):
            return block
    shown_blocks = (block for block in _list_blocks(owner) if _is_shown_in(block, owner))
    return next((block for block in shown_blocks if block.is_loaded()), None)


def _list_blocks(owner: QWidget) -> list["AudioBlock"]:
    """The blocks of the owner and of its areas docked elsewhere."""
    blocks = owner.findChildren(AudioBlock)
    for home in owner.findChildren(AreaHome):
        if home.area.is_away():
            blocks += _list_blocks(home.area)
    return [block for block in blocks if is_logically_inside(block, owner)]


def _is_shown_in(block: "AudioBlock", owner: QWidget) -> bool:
    """Shown in the owner, or on screen in an area of the owner docked elsewhere."""
    return block.isVisibleTo(owner) if owner.isAncestorOf(block) else block.isVisible()


def _find_focused_owner() -> QWidget | None:
    """The nearest tab or window with Space around the focused widget, wherever its areas are docked."""
    focused_widget = QApplication.focusWidget()
    if focused_widget is None:
        return None
    for widget in (focused_widget, *iterate_logical_ancestors(focused_widget)):
        if widget.findChild(QShortcut, _SPACE_SHORTCUT_NAME, Qt.FindChildOption.FindDirectChildrenOnly) is not None:
            return widget
    return None


def _toggle_block_of(owner: QWidget) -> None:
    block = find_block_to_play(owner)
    if block is not None:
        block.toggle_play_pause()


def _remember_used(block: "AudioBlock") -> None:
    _last_used_blocks[:] = [reference for reference in _last_used_blocks if reference() not in (None, block)]
    _last_used_blocks.insert(0, weakref.ref(block))


def pause_every_block() -> None:
    """Stop the sound of every block (e.g. a window closing)."""
    for block in list(_live_blocks):
        if isValid(block):
            block.pause()


class AudioBlock(QFrame):
    playback_started = Signal()  # this block starts playing (every other block is paused)
    activated = Signal()  # the user acted on this block: Space now plays / pauses it

    def __init__(self, waveform_height: int, is_header_wrapping: bool = False, parent: QWidget | None = None) -> None:
        """`is_header_wrapping`: the header row wraps in a narrow column (never a width that cuts the card)."""
        super().__init__(parent)
        set_style_role(self, "card")
        self._is_audio_shown = False
        self.waveform_view = WaveformView()
        self.waveform_view.setFixedHeight(waveform_height)
        self.transport_bar = TransportBar()
        self.playback = AudioPlayback(self)
        self.volume_note_label = QLabel()
        set_text_role(self.volume_note_label, "muted")
        self.volume = AudioVolume(self.waveform_view, self.playback, self.volume_note_label)
        self._build_block_layout(is_header_wrapping)
        self._connect_shared_parts()
        self.show_waveform(False)
        self.activated.connect(lambda: _remember_used(self))
        _live_blocks.add(self)
        follow_changes(self, on_language_change=self.retranslate)

    # ----- What every block does --------------------------------------------------------

    def show_audio(
        self, file_path: Path, waveform_peaks: WaveformPeaks, duration_seconds: float, gain: RushGain | None = None
    ) -> None:
        """The file was read: draw its waveform, get ready to play it (with its volume changes, when given)."""
        self.waveform_view.show_peaks(waveform_peaks, duration_seconds)
        self.transport_bar.set_duration(duration_seconds)
        self.playback.load(file_path)
        if gain is not None:
            self.volume.set_gain(gain)
        self._is_audio_shown = True
        self.show_waveform(True)

    def show_waveform(self, is_shown: bool) -> None:
        """The waveform and its controller (hidden while the file is read, or missing)."""
        self.waveform_view.setVisible(is_shown)
        self.transport_bar.setVisible(is_shown)

    def is_loaded(self) -> bool:
        return self._is_audio_shown

    def forget_audio(self) -> None:
        """No file any more: the sound stops, the waveform hides."""
        self.release()
        self._is_audio_shown = False
        self.show_waveform(False)

    def pause(self) -> None:
        self.playback.pause()

    def hideEvent(self, event: QHideEvent) -> None:
        """Another tab or episode is shown, the window closed: the block stops sounding."""
        self.pause()
        super().hideEvent(event)

    def release(self) -> None:
        """Stop the sound and free the file (the block is removed, or shows another file)."""
        self.playback.unload()

    def retranslate(self) -> None:
        self.volume.retranslate()

    # ----- Hooks: what a block may do otherwise -----------------------------------------

    def toggle_play_pause(self) -> None:
        if self.is_loaded():
            self.playback.toggle_play_pause()

    def stop(self) -> None:
        self.playback.stop()

    def show_whole(self) -> None:
        """ "Whole file"."""
        self.waveform_view.fit_whole_file()

    def go_to_time(self, seconds: float) -> None:
        """Move the playhead (and the playback) there, keeping the zoom level."""
        if not self.is_loaded():
            return
        self.playback.seek(seconds)
        self.waveform_view.center_on(seconds)
        self.activated.emit()

    def on_position(self, seconds: float) -> None:
        """The playback moved: the controller and the playhead follow."""
        self.transport_bar.set_position(seconds)
        self.waveform_view.set_playhead(seconds, self.playback.is_playing())

    def on_playing_changed(self, is_playing: bool) -> None:
        """The playback started or stopped: the controller shows it; a start pauses every other block."""
        self.transport_bar.set_playing(is_playing)
        if is_playing:
            for block in list(_live_blocks):
                if block is not self and isValid(block):
                    block.pause()
            self.playback_started.emit()
            self.activated.emit()

    def build_waveform_menu(self) -> QMenu:
        """The waveform's right-click menu: reset the volume of the selection or of the whole file."""
        waveform_menu = QMenu(self)
        self.volume.add_reset_entries(waveform_menu, self.waveform_view.get_selection())
        return waveform_menu

    # ----- Layout -------------------------------------------------------------------------

    def add_below(self, widget: QWidget) -> None:
        """A part of the block under its controller (a transcript, a text…)."""
        self.block_layout.addWidget(widget)

    def _build_block_layout(self, is_header_wrapping: bool) -> None:
        self.block_layout = QVBoxLayout(self)
        self.block_layout.setContentsMargins(SPACING_M, SPACING_S, SPACING_M, SPACING_M)
        self.block_layout.setSpacing(SPACING_S)
        if is_header_wrapping:
            header_row = QWidget()
            self.header_layout = FlowLayout(header_row, SPACING_S, SPACING_S)
            self.header_layout.setContentsMargins(0, 0, 0, 0)
            self.block_layout.addWidget(header_row)
        else:
            self.header_layout = QHBoxLayout()
            self.header_layout.setSpacing(SPACING_S)
            self.block_layout.addLayout(self.header_layout)
        self.block_layout.addWidget(self.waveform_view)
        self.block_layout.addWidget(self.transport_bar)

    def _connect_shared_parts(self) -> None:
        self.playback.position_changed.connect(lambda seconds: self.on_position(seconds))
        self.playback.playing_changed.connect(lambda is_playing: self.on_playing_changed(is_playing))
        self.waveform_view.seek_requested.connect(self.playback.seek)
        self.waveform_view.seek_requested.connect(self.activated)
        self.waveform_view.context_menu_requested.connect(self._show_block_waveform_menu)
        transport_bar = self.transport_bar
        transport_bar.play_pause_clicked.connect(lambda: self.toggle_play_pause())
        transport_bar.stop_clicked.connect(lambda: self.stop())
        transport_bar.zoom_in_clicked.connect(self.waveform_view.zoom_in)
        transport_bar.zoom_out_clicked.connect(self.waveform_view.zoom_out)
        transport_bar.fit_clicked.connect(lambda: self.show_whole())
        transport_bar.time_code_entered.connect(lambda seconds: self.go_to_time(seconds))
        for button_signal in (
            transport_bar.play_pause_clicked,
            transport_bar.stop_clicked,
            transport_bar.zoom_in_clicked,
            transport_bar.zoom_out_clicked,
            transport_bar.fit_clicked,
        ):
            button_signal.connect(self.activated)

    def _show_block_waveform_menu(self, global_position: QPoint) -> None:
        if not self.is_loaded():
            return
        waveform_menu = self.build_waveform_menu()
        show_menu(waveform_menu, global_position)
