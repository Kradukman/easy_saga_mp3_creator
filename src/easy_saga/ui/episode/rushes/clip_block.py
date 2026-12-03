"""One take of a dialog in Rushes ▸ Characters and Rushes ▸ Takes: a clip of a rush, shown and played on its own.

An audio block (`ui/common/audio_block.py`: waveform, playback, controller, volume, one plays at a time) limited to the
clip: the waveform shows the clip (a band) with a margin on each side, and Play plays the clip only (the hooks
`toggle_play_pause`, `stop`, `show_whole`, `go_to_time`, `on_position` say so). Dragging an edge of the band trims or
extends the clip (`times_changed`); a drag up or down changes the volume of the clip's passage (the rush's gain,
shared with its block in the Rushes tab: `gain_changed`), reset from the right-click menu. The header has the rush,
the clip's times, its kind (a button per kind with its color dot, a second click clears it; Outtake and Blooper set it
aside: it leaves the dialog's takes), Unlink and Move…; under the controller, its text.
The block only shows and asks: the tab applies the changes to the rush's transcript.
"""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QLabel, QLineEdit, QMenu, QToolButton

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipMarks, TakeKind
from easy_saga.ui.common.audio_block import AudioBlock
from easy_saga.ui.common.line_sounds.match_label import MatchLabel
from easy_saga.ui.common.take_colors import get_take_colors_notifier
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.take_kind_presentation import (
    ALL_KINDS_IN_MENU_ORDER,
    get_take_kind_icon,
    get_take_kind_name,
)

CLIP_WAVEFORM_HEIGHT = 110
_END_TOLERANCE_SECONDS = 0.05  # a play from just before the end starts the clip again


class ClipBlock(AudioBlock):
    """A clip (rush path + row in its transcript) with its waveform, controller, kind and text."""

    kind_chosen = Signal(object)  # TakeKind or None
    unlink_requested = Signal()
    move_requested = Signal()  # "Move to another line…": the tab asks which dialog
    text_edited = Signal(str)
    times_changed = Signal(float, float)  # the clip trimmed or extended: (start, end) in seconds
    gain_changed = Signal(object, bool)  # (the rush's new RushGain, is the change finished)

    def __init__(
        self,
        rush_path: Path,
        row: int,
        segment: SubtitleSegment,
        clip_marks: ClipMarks,
        waveform_peaks: WaveformPeaks | None,
        duration_seconds: float,
        rush_gain: RushGain = RushGain(),
    ) -> None:
        super().__init__(CLIP_WAVEFORM_HEIGHT, is_header_wrapping=True)  # narrow takes column: the header wraps
        self.rush_path = rush_path
        self.row = row
        self.segment = segment
        self._build_header(clip_marks.kind)
        self.text_field = QLineEdit(segment.text)
        self.text_field.setAcceptDrops(False)  # a file dropped would write its path in the text
        self.text_field.editingFinished.connect(self._on_text_edited)
        self.add_below(self.text_field)
        self.volume.set_gain(rush_gain)
        self.volume.gain_changed.connect(self.gain_changed)
        self.waveform_view.clip_edges_changed.connect(self._on_clip_edges_changed)
        if waveform_peaks is not None:
            self.show_audio(rush_path, waveform_peaks, duration_seconds)
            self.waveform_view.show_clip(segment.start_seconds, segment.end_seconds)
            self.transport_bar.set_duration(segment.end_seconds - segment.start_seconds)
            self.playback.seek(segment.start_seconds)
        self.retranslate()

    def get_chosen_kind(self) -> TakeKind | None:
        """The kind whose button is down (the group is not exclusive, so Qt's checkedButton() does not tell)."""
        for kind_index, take_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            if self.kind_buttons.button(kind_index).isChecked():
                return take_kind
        return None

    def retranslate(self) -> None:
        super().retranslate()
        self.times_label.setText(
            f"{format_time_code(self.segment.start_seconds)} – {format_time_code(self.segment.end_seconds)}"
        )
        for kind_index, take_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            self.kind_buttons.button(kind_index).setText(get_take_kind_name(take_kind))
        self.unlink_button.setText(self.tr("Unlink"))
        self.unlink_button.setToolTip(self.tr("This clip is not a take of this dialog"))
        self.move_button.setText(self.tr("Move to another line…"))
        self.move_button.setToolTip(self.tr("This clip is a take of another dialog: choose it"))
        self.text_field.setPlaceholderText(self.tr("What is said in the clip"))
        if not self.is_loaded():
            self.times_label.setText(self.times_label.text() + "  " + self.tr("(the rush is still loading)"))

    # ----- The clip plays alone (hooks of AudioBlock) ------------------------------------

    def toggle_play_pause(self) -> None:
        """Play the clip (from its start, unless paused inside it), or pause."""
        if not self.is_loaded():
            return
        if not self.playback.is_playing():
            position = self.playback.get_position_seconds()
            is_inside_clip = self.segment.start_seconds <= position < self.segment.end_seconds - _END_TOLERANCE_SECONDS
            if not is_inside_clip:
                self.playback.seek(self.segment.start_seconds)
        self.playback.toggle_play_pause()

    def stop(self) -> None:
        """Stop at the clip's start."""
        self.playback.pause()
        self.playback.seek(self.segment.start_seconds)

    def show_whole(self) -> None:
        """ "Whole file" in a clip block: the whole clip, with its margins."""
        self.waveform_view.show_clip(self.segment.start_seconds, self.segment.end_seconds)

    def go_to_time(self, clip_seconds: float) -> None:
        """A time typed in the clip's time code: counted from the clip's start, like the one shown."""
        self.playback.seek(self.segment.start_seconds + clip_seconds)
        self.activated.emit()

    def on_position(self, seconds: float) -> None:
        """The clip plays alone: at its end, the playback stops and goes back to its start."""
        if self.playback.is_playing() and seconds >= self.segment.end_seconds:
            self.stop()
            return
        self.transport_bar.set_position(max(0.0, seconds - self.segment.start_seconds))
        self.waveform_view.set_playhead(seconds, self.playback.is_playing())

    def build_waveform_menu(self) -> QMenu:
        """The clip waveform's right-click menu: reset the volume of the clip or of the whole rush."""
        waveform_menu = QMenu(self)
        self.volume.add_reset_entries(waveform_menu, self.waveform_view.get_clip_band(), is_clip=True)
        return waveform_menu

    # ----- Its own parts ------------------------------------------------------------------

    def _build_header(self, take_kind: TakeKind | None) -> None:
        self.file_name_label = QLabel(self.rush_path.name)
        self.file_name_label.setToolTip(str(self.rush_path))
        set_text_role(self.file_name_label, "section")
        self.times_label = QLabel()
        set_text_role(self.times_label, "muted")
        self.times_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )  # to copy them
        self.match_label = MatchLabel()
        self.match_label.hide()
        self.kind_buttons = QButtonGroup(self)
        self.kind_buttons.setExclusive(False)  # a second click on the chosen kind clears it
        for kind_index, button_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            kind_button = QToolButton()
            kind_button.setCheckable(True)
            kind_button.setAutoRaise(True)
            kind_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            kind_button.setChecked(button_kind == take_kind)
            self.kind_buttons.addButton(kind_button, kind_index)
        self.kind_buttons.idClicked.connect(self._on_kind_clicked)
        self._show_kind_colors()
        get_take_colors_notifier().colors_changed.connect(self._show_kind_colors)
        self.unlink_button = QToolButton()
        self.unlink_button.setAutoRaise(True)
        self.unlink_button.clicked.connect(self.unlink_requested)
        self.move_button = QToolButton()
        self.move_button.setAutoRaise(True)
        self.move_button.clicked.connect(self.move_requested)
        for header_widget in (
            self.file_name_label,
            self.times_label,
            self.match_label,
            self.volume_note_label,
            *self.kind_buttons.buttons(),
            self.unlink_button,
            self.move_button,
        ):
            self.header_layout.addWidget(header_widget)

    def _show_kind_colors(self) -> None:
        """Each kind button's dot, in the kind's color (again after the user changes the take colors)."""
        for kind_index, button_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            self.kind_buttons.button(kind_index).setIcon(get_take_kind_icon(button_kind))

    def _on_clip_edges_changed(self, start_seconds: float, end_seconds: float) -> None:
        """An edge of the clip was dropped: its new times (rounded to the millisecond, as in the SRT)."""
        start_seconds, end_seconds = round(start_seconds, 3), round(end_seconds, 3)
        if (start_seconds, end_seconds) == (self.segment.start_seconds, self.segment.end_seconds):
            return
        self.segment = replace(self.segment, start_seconds=start_seconds, end_seconds=end_seconds)
        self.transport_bar.set_duration(end_seconds - start_seconds)
        self.retranslate()
        self.times_changed.emit(start_seconds, end_seconds)
        self.activated.emit()

    def _on_kind_clicked(self, kind_index: int) -> None:
        clicked_button = self.kind_buttons.button(kind_index)
        for kind_button in self.kind_buttons.buttons():
            if kind_button is not clicked_button:
                kind_button.setChecked(False)
        self.kind_chosen.emit(self.get_chosen_kind())
        self.activated.emit()

    def _on_text_edited(self) -> None:
        if self.text_field.text() != self.segment.text:
            self.text_edited.emit(self.text_field.text())
