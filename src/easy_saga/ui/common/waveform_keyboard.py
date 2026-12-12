"""The keys of a focused waveform: what the mouse does on it, done from the keyboard (EN 301 549; rules: the
expert-accessibility skill).

- ← / → jump (the arrows of `audio_block.install_arrows_to_jump`, not here); Shift+← / Shift+→ jump and select
  from where the playhead was (`selecting_jump_requested`, the block knows the jump);
- ↑ / ↓: the volume of the clip, else the selection, else the whole file, by `keyboard_step_db` (rushes.toml);
- [ / ]: the clip's start / end at the playhead (clip blocks);
- Home / End: the playhead to the start / end (of the clip, in a clip block);
- + (or =) / - / 0: zoom in, zoom out, the whole file;
- Esc clears the selection, Shift+F10 opens the menu: in `WaveformView`.
Each key's result is announced to the screen reader (`waveform_accessibility.announce`).
"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QKeyEvent

from easy_saga.audio.time_code import format_time_code
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.rushes.rush_gain import get_gain_db_at
from easy_saga.ui.common.waveform_accessibility import announce, describe_span

if TYPE_CHECKING:
    from easy_saga.ui.common.waveform_view import WaveformView

# Shift is part of some keys ("+" on many layouts); Ctrl, Alt and Meta combinations belong to the app's shortcuts.
_FREE_MODIFIERS = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier


def handle_waveform_key(view: "WaveformView", event: QKeyEvent) -> bool:
    """Act on a key pressed on the waveform; False when it is not one of its keys."""
    if event.modifiers() & ~_FREE_MODIFIERS or not view.has_audio():
        return False
    key = Qt.Key(event.key())
    is_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
    if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
        if not is_shift:
            return False  # the block's arrow shortcut jumps
        view.selecting_jump_requested.emit(-1 if key == Qt.Key.Key_Left else 1)
        return True
    key_action = _KEY_ACTIONS.get(key)
    if key_action is None:
        return False
    key_action(view)
    view.refresh_description()
    return True


def _volume_up(view: "WaveformView") -> None:
    _change_volume(view, get_configuration().rushes.volume.keyboard_step_db)


def _volume_down(view: "WaveformView") -> None:
    _change_volume(view, -get_configuration().rushes.volume.keyboard_step_db)


def _change_volume(view: "WaveformView", added_db: float) -> None:
    span_start, span_end = view.get_gain_span()
    view.gain_change_requested.emit(span_start, span_end, added_db, True)
    gain_db = get_gain_db_at(view.get_gain(), (span_start + span_end) / 2)
    if view.get_clip_band() is not None:
        text = QCoreApplication.translate("WaveformView", "Volume of the clip: {0:+.1f} dB")
    elif view.get_selection() is not None:
        text = QCoreApplication.translate("WaveformView", "Volume of the selection: {0:+.1f} dB")
    else:
        text = QCoreApplication.translate("WaveformView", "Volume of the whole file: {0:+.1f} dB")
    announce(view, text.format(gain_db))


def _clip_start_to_playhead(view: "WaveformView") -> None:
    _move_clip_edge(view, is_start=True)


def _clip_end_to_playhead(view: "WaveformView") -> None:
    _move_clip_edge(view, is_start=False)


def _move_clip_edge(view: "WaveformView", is_start: bool) -> None:
    clip_band = view.get_clip_band()
    if clip_band is None:
        return
    playhead_seconds = view.get_playhead_seconds()
    clip_start, clip_end = clip_band
    if (is_start and playhead_seconds >= clip_end) or (not is_start and playhead_seconds <= clip_start):
        announce(view, QCoreApplication.translate("WaveformView", "The clip's start must stay before its end"))
        return
    new_band = (playhead_seconds, clip_end) if is_start else (clip_start, playhead_seconds)
    view.set_clip_band(*new_band)
    announce(view, QCoreApplication.translate("WaveformView", "Clip {0}").format(describe_span(*new_band)))


def _go_to_start(view: "WaveformView") -> None:
    _go_to(view, (view.get_clip_band() or (0.0, 0.0))[0])


def _go_to_end(view: "WaveformView") -> None:
    _go_to(view, (view.get_clip_band() or (0.0, view.get_duration_seconds()))[1])


def _go_to(view: "WaveformView", seconds: float) -> None:
    view.seek_requested.emit(seconds)
    view.center_on(seconds)
    announce(view, QCoreApplication.translate("WaveformView", "Playhead {0}").format(format_time_code(seconds)))


def _zoom_in(view: "WaveformView") -> None:
    view.zoom_in()
    _announce_shown_range(view)


def _zoom_out(view: "WaveformView") -> None:
    view.zoom_out()
    _announce_shown_range(view)


def _show_whole_file(view: "WaveformView") -> None:
    view.fit_whole_file()
    _announce_shown_range(view)


def _announce_shown_range(view: "WaveformView") -> None:
    visible_start, visible_end = view.get_visible_time_range()
    announce(
        view, QCoreApplication.translate("WaveformView", "Shown: {0}").format(describe_span(visible_start, visible_end))
    )


_KEY_ACTIONS = {
    Qt.Key.Key_Up: _volume_up,
    Qt.Key.Key_Down: _volume_down,
    Qt.Key.Key_BracketLeft: _clip_start_to_playhead,
    Qt.Key.Key_BracketRight: _clip_end_to_playhead,
    Qt.Key.Key_Home: _go_to_start,
    Qt.Key.Key_End: _go_to_end,
    Qt.Key.Key_Plus: _zoom_in,
    Qt.Key.Key_Equal: _zoom_in,
    Qt.Key.Key_Minus: _zoom_out,
    Qt.Key.Key_0: _show_whole_file,
}
