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
- **← and → jump back and forward** in the block playing, else in the one used last (selected: clicked, its own
  parts such as a rush's SRT focused, or an area linked to it by `AudioBlock.link_area` focused), else nothing; by
  seconds or by a percentage of the sound (Settings ▸ General: `read_jump_unit`, `read_jump_value`). A text being
  edited keeps its arrows, and so does a table or tree linked to no block; on a focused waveform, Shift with them
  selects (its other keys: `waveform_keyboard.py`);
- the waveforms come from the cache when the file did not change (`get_waveform_cache_folder`).
A block changes what differs through hooks: `on_position` (a clip stops at its end), `toggle_play_pause`, `stop`,
`show_whole`, `go_to_time`, `build_waveform_menu`, `on_playing_changed`; `jump` is shared by every block.

Adding a feature to an audio block: if every block would want it (playback, waveform, controller, volume, keyboard),
it goes here; if only one kind of audio needs it (a transcript, a clip's edges, a take's kind, tags), in that block.
"""

import weakref
from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSettings, Qt, Signal
from PySide6.QtGui import QHideEvent, QKeyEvent, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSlider,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QTabBar,
    QVBoxLayout,
    QWidget,
)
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
_ARROW_SHORTCUT_NAME = "arrow_to_jump"
_live_blocks: "weakref.WeakSet[AudioBlock]" = weakref.WeakSet()  # one plays at a time
_last_used_blocks: "list[weakref.ref[AudioBlock]]" = []  # the last one first (Space plays it)
_linked_areas: "weakref.WeakKeyDictionary[QWidget, weakref.ref[AudioBlock]]" = weakref.WeakKeyDictionary()
_followed_applications: "weakref.WeakSet[QApplication]" = weakref.WeakSet()  # the focus selects blocks there
_arrow_shortcuts: "weakref.WeakSet[QShortcut]" = weakref.WeakSet()  # off while an arrow is passed on to a widget

# The arrows' jump (Settings ▸ General): by seconds, or by a percentage of the sound (of the clip in a clip block).
JUMP_UNIT_SETTING = "audio/jump_unit"
JUMP_SECONDS_SETTING = "audio/jump_seconds"
JUMP_PERCENT_SETTING = "audio/jump_percent"
JUMP_IN_SECONDS = "seconds"
JUMP_IN_PERCENT = "percent"
DEFAULT_JUMP_SECONDS = 5.0
DEFAULT_JUMP_PERCENT = 5.0
JUMP_SECONDS_LIMITS = (0.5, 600.0)
JUMP_PERCENT_LIMITS = (1.0, 50.0)
_PERCENT_OF_WHOLE = 100.0
# Widgets that move with the arrows themselves: they keep them when they belong to no block.
_ARROW_USING_WIDGETS = (QAbstractItemView, QAbstractSlider, QComboBox, QTabBar)


def read_jump_unit() -> str:
    """How the arrows jump: `JUMP_IN_SECONDS` (until the user chooses) or `JUMP_IN_PERCENT`."""
    unit = QSettings().value(JUMP_UNIT_SETTING, JUMP_IN_SECONDS, str)
    return unit if unit in (JUMP_IN_SECONDS, JUMP_IN_PERCENT) else JUMP_IN_SECONDS


def save_jump_unit(unit: str) -> None:
    """Save the unit of the arrow keys' jumps: seconds or percent."""
    QSettings().setValue(JUMP_UNIT_SETTING, unit)


def read_jump_value(unit: str) -> float:
    """The jump in this unit (seconds, or percent of the sound), each unit keeping its own value."""
    setting, default, (smallest, largest) = _describe_jump(unit)
    return min(max(QSettings().value(setting, default, float), smallest), largest)


def save_jump_value(unit: str, value: float) -> None:
    """Save the length of the arrow keys' jumps in that unit."""
    setting, _default, _limits = _describe_jump(unit)
    QSettings().setValue(setting, value)


def get_jump_limits(unit: str) -> tuple[float, float]:
    """The smallest and largest jump in this unit."""
    return _describe_jump(unit)[2]


def _describe_jump(unit: str) -> tuple[str, float, tuple[float, float]]:
    if unit == JUMP_IN_PERCENT:
        return JUMP_PERCENT_SETTING, DEFAULT_JUMP_PERCENT, JUMP_PERCENT_LIMITS
    return JUMP_SECONDS_SETTING, DEFAULT_JUMP_SECONDS, JUMP_SECONDS_LIMITS


def get_waveform_cache_folder() -> Path:
    """Where the waveforms are saved once computed (this computer's cache folder)."""
    return get_app_cache_folder() / _WAVEFORM_CACHE_FOLDER_NAME


def install_space_to_play(owner: QWidget) -> QShortcut:
    """Space and the arrows, anywhere in `owner` (a tab, a window).

    Space plays or pauses the audio block of `owner` used last (clicked, played, sought, focused), else its first
    block that is shown and loaded. The arrows: `install_arrows_to_jump`. Returns Space's shortcut.
    """
    space_shortcut = _install_key(
        owner, Qt.Key.Key_Space, lambda: _toggle_block_of(_find_focused_owner(_SPACE_SHORTCUT_NAME) or owner)
    )
    space_shortcut.setObjectName(_SPACE_SHORTCUT_NAME)
    install_arrows_to_jump(owner)
    return space_shortcut


def install_arrows_to_jump(owner: QWidget) -> None:
    """← and →, anywhere in `owner`, jump back and forward in the block playing, else in the one used last
    (`find_block_to_jump`). Alone where Space means something else (Finish's table checks its rows with it)."""
    for key, direction in ((Qt.Key.Key_Left, -1), (Qt.Key.Key_Right, 1)):
        arrow_shortcut = _install_key(owner, key, partial(_on_arrow, owner, key, direction))
        arrow_shortcut.setObjectName(_ARROW_SHORTCUT_NAME)
        _arrow_shortcuts.add(arrow_shortcut)


def find_block_to_jump(owner: QWidget) -> "AudioBlock | None":
    """The block the arrows move in `owner`: the one playing, else the one used last there, else None."""
    for block in list(_live_blocks):
        if isValid(block) and block.playback.is_playing() and is_logically_inside(block, owner):
            return block
    for block_reference in _last_used_blocks:
        block = block_reference()
        if block is not None and isValid(block) and is_logically_inside(block, owner) and _is_shown_in(block, owner):
            return block
    return None


def find_block_of_widget(widget: QWidget) -> "AudioBlock | None":
    """The block `widget` is a part of, or is in an area linked to; None for any other widget."""
    for ancestor in (widget, *iterate_logical_ancestors(widget)):
        if isinstance(ancestor, AudioBlock):
            return ancestor
        linked_block = _linked_areas.get(ancestor)
        if linked_block is not None and linked_block() is not None and isValid(linked_block()):
            return linked_block()
    return None


def _install_key(owner: QWidget, key: Qt.Key, on_pressed: Callable[[], None]) -> QShortcut:
    key_shortcut = QShortcut(QKeySequence(key), owner)
    key_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    key_shortcut.activated.connect(on_pressed)
    # An area docked in a tab that has these keys too: the focus says which one is meant.
    key_shortcut.activatedAmbiguously.connect(key_shortcut.activated)
    return key_shortcut


def _on_arrow(owner: QWidget, key: Qt.Key, direction: int) -> None:
    """Jump in the block to move; a table or tree belonging to no block gets its arrow back."""
    focused_widget = QApplication.focusWidget()
    if isinstance(focused_widget, _ARROW_USING_WIDGETS) and find_block_of_widget(focused_widget) is None:
        _pass_arrow_on(focused_widget, key)
        return
    block = find_block_to_jump(_find_focused_owner(_ARROW_SHORTCUT_NAME) or owner)
    if block is not None:
        block.jump(direction)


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


def _find_focused_owner(shortcut_name: str) -> QWidget | None:
    """The nearest tab or window with this key (Space, the arrows) around the focused widget, wherever its areas are
    docked."""
    focused_widget = QApplication.focusWidget()
    if focused_widget is None:
        return None
    for widget in (focused_widget, *iterate_logical_ancestors(focused_widget)):
        if widget.findChild(QShortcut, shortcut_name, Qt.FindChildOption.FindDirectChildrenOnly) is not None:
            return widget
    return None


def _toggle_block_of(owner: QWidget) -> None:
    block = find_block_to_play(owner)
    if block is not None:
        block.toggle_play_pause()


def _pass_arrow_on(widget: QWidget, key: Qt.Key) -> None:
    """Give the arrow to the widget, the shortcuts off meanwhile (else they would take it again)."""
    shortcuts = [shortcut for shortcut in _arrow_shortcuts if isValid(shortcut)]
    for shortcut in shortcuts:
        shortcut.setEnabled(False)
    try:
        QApplication.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    finally:
        for shortcut in shortcuts:
            shortcut.setEnabled(True)


def _follow_focus() -> None:
    """Once per application: the focus entering a block's parts, or an area linked to it, selects the block."""
    application = QApplication.instance()
    if application is None or application in _followed_applications:
        return
    _followed_applications.add(application)
    application.focusChanged.connect(_on_focus_changed)


def _on_focus_changed(_old_widget: QWidget | None, new_widget: QWidget | None) -> None:
    if new_widget is None or not isValid(new_widget):
        return
    block = find_block_of_widget(new_widget)
    if block is not None:
        block.activated.emit()


def _remember_used(block: "AudioBlock") -> None:
    _last_used_blocks[:] = [reference for reference in _last_used_blocks if reference() not in (None, block)]
    _last_used_blocks.insert(0, weakref.ref(block))


def pause_every_block() -> None:
    """Stop the sound of every block (e.g. a window closing)."""
    for block in list(_live_blocks):
        if isValid(block):
            block.pause()


class AudioBlock(QFrame):
    """A card showing and playing one audio file: header, waveform, transport bar and keys; every audio block inherits
    it.
    """

    playback_started = Signal()  # this block starts playing (every other block is paused)
    activated = Signal()  # the user acted on this block: Space now plays / pauses it

    def __init__(self, waveform_height: int, is_header_wrapping: bool = False, parent: QWidget | None = None) -> None:
        """`is_header_wrapping`: the header row wraps in a narrow column (never a width that cuts the card)."""
        super().__init__(parent)
        set_style_role(self, "card")
        self._is_audio_shown = False
        self._duration_seconds = 0.0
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
        _follow_focus()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- What every block does --------------------------------------------------------

    def show_audio(
        self, file_path: Path, waveform_peaks: WaveformPeaks, duration_seconds: float, gain: RushGain | None = None
    ) -> None:
        """The file was read: draw its waveform, get ready to play it (with its volume changes, when given)."""
        self.waveform_view.show_peaks(waveform_peaks, duration_seconds)
        self.waveform_view.set_audio_name(file_path.name)
        self.transport_bar.set_duration(duration_seconds)
        self.playback.load(file_path)
        if gain is not None:
            self.volume.set_gain(gain)
        self._duration_seconds = duration_seconds
        self._is_audio_shown = True
        self.show_waveform(True)

    def show_waveform(self, is_shown: bool) -> None:
        """The waveform and its controller (hidden while the file is read, or missing)."""
        self.waveform_view.setVisible(is_shown)
        self.transport_bar.setVisible(is_shown)

    def is_loaded(self) -> bool:
        """True when the audio is loaded and shown."""
        return self._is_audio_shown

    def forget_audio(self) -> None:
        """No file any more: the sound stops, the waveform hides."""
        self.release()
        self._is_audio_shown = False
        self.show_waveform(False)

    def pause(self) -> None:
        """Pause the playing."""
        self.playback.pause()

    def jump(self, direction: int, is_selecting: bool = False) -> None:
        """← (-1) or → (1): move the playhead by the jump of Settings, playing or paused as before, inside the sound
        (inside its clip in a clip block); `is_selecting` (Shift): the selection follows, from where it started."""
        if not self.is_loaded():
            return
        span_start, span_end = self.waveform_view.get_clip_band() or (0.0, self._duration_seconds)
        unit = read_jump_unit()
        step = read_jump_value(unit)
        if unit == JUMP_IN_PERCENT:
            step = step / _PERCENT_OF_WHOLE * (span_end - span_start)
        position_before = self.playback.get_position_seconds()
        position = min(max(position_before + direction * step, span_start), span_end)
        self.playback.seek(position)
        if is_selecting:
            self.waveform_view.extend_selection_to(position_before, position)
        visible_start, visible_end = self.waveform_view.get_visible_time_range()
        if not visible_start <= position <= visible_end:
            self.waveform_view.center_on(position)
        self.activated.emit()

    def link_area(self, area: QWidget) -> None:
        """The focus entering `area` (e.g. Finish's subtitle table) selects this block, as if inside it."""
        _linked_areas[area] = weakref.ref(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A click anywhere on the card selects it (Space and the arrows then act on it)."""
        self.activated.emit()
        super().mousePressEvent(event)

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
        """Play, or pause when playing; nothing before the audio is loaded."""
        if self.is_loaded():
            self.playback.toggle_play_pause()

    def stop(self) -> None:
        """Stop the playing."""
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
        if not is_playing:
            self.waveform_view.refresh_description()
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
        self.waveform_view.selecting_jump_requested.connect(partial(self.jump, is_selecting=True))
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
