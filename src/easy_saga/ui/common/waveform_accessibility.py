"""What a screen reader says about a waveform (EN 301 549 11.5; rules: the expert-accessibility skill).

A waveform is a picture: VoiceOver or NVDA hear nothing from it by themselves. `WaveformView` gives them:
- a name: "Waveform of <file>";
- a description of its state, rebuilt after each action (not at each playback tick): the playhead, the selection,
  the clip, the passages whose volume changed, the saturated passages, and a reminder of the keys;
- an announcement of each key's result (`announce`), said without moving the focus.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtWidgets import QWidget

from easy_saga.audio.time_code import format_time_code


@dataclass(frozen=True)
class WaveformState:
    """What the description of a waveform says; times in seconds, spans as (start, end)."""

    playhead_seconds: float
    duration_seconds: float
    selection: tuple[float, float] | None
    clip: tuple[float, float] | None
    changed_volume_passages: int
    saturated_passages: int


def describe_waveform(state: WaveformState) -> str:
    """The waveform's state in sentences, then its keys (with the clip's keys in a clip block)."""
    sentences = [
        QCoreApplication.translate("WaveformView", "Playhead {0} of {1}.").format(
            format_time_code(state.playhead_seconds), format_time_code(state.duration_seconds)
        )
    ]
    if state.selection is not None:
        sentences.append(
            QCoreApplication.translate("WaveformView", "Selection {0}.").format(describe_span(*state.selection))
        )
    if state.clip is not None:
        sentences.append(QCoreApplication.translate("WaveformView", "Clip {0}.").format(describe_span(*state.clip)))
    if state.changed_volume_passages:
        sentences.append(
            QCoreApplication.translate("WaveformView", "Passages with a volume change: {0}.").format(
                state.changed_volume_passages
            )
        )
    if state.saturated_passages:
        sentences.append(
            QCoreApplication.translate("WaveformView", "Saturated passages: {0}.").format(state.saturated_passages)
        )
    sentences.append(
        QCoreApplication.translate(
            "WaveformView",
            "Keys: Left and Right move the playhead, Shift with them selects, Up and Down change the volume, "
            "Home and End go to the start and the end, + and - zoom, 0 shows the whole file, "
            "Shift+F10 opens the menu.",
        )
    )
    if state.clip is not None:
        sentences.append(
            QCoreApplication.translate("WaveformView", "[ and ] set the clip's start and end at the playhead.")
        )
    return " ".join(sentences)


def describe_span(start_seconds: float, end_seconds: float) -> str:
    """A passage said aloud: "00:00:10.000 to 00:00:15.000"."""
    return QCoreApplication.translate("WaveformView", "{0} to {1}").format(
        format_time_code(start_seconds), format_time_code(end_seconds)
    )


def announce(widget: QWidget, text: str) -> None:
    """Have the screen reader say `text` now, the focus staying where it is."""
    QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, text))
