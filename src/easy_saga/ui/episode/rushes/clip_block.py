"""One take of a dialog in Rushes ▸ Characters and Rushes ▸ Takes: a clip of a rush, shown and played on its own.

A card like the rush block, with the same waveform, playback and controller, but limited to the clip: the waveform
shows the clip (a band) with a margin on each side, and Play plays the clip only. Dragging an edge of the band
trims or extends the clip (`times_changed`); a drag up or down changes the volume of the clip's passage (the rush's
gain, shared with its block in the Rushes tab: `gain_changed`), reset from the right-click menu. The header has the
rush, the clip's times, its kind (a button per kind, a second click clears it; Outtake and Blooper set it aside:
it leaves the dialog's takes) and Unlink; under the controller, its text.
The block only shows and asks: the tab applies the changes to the rush's transcript.
"""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QLabel, QLineEdit, QMenu, QToolButton, QVBoxLayout, QWidget

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.audio.time_code import format_time_code
from easy_saga.audio.waveform_peaks import WaveformPeaks
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import ClipMarks, TakeKind
from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, SPACING_S
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.common.audio_playback import AudioPlayback
from easy_saga.ui.common.transport_bar import TransportBar
from easy_saga.ui.common.audio_volume import AudioVolume
from easy_saga.ui.common.waveform_view import WaveformView
from easy_saga.ui.episode.rushes.take_kind_presentation import (
    ALL_KINDS_IN_MENU_ORDER,
    get_take_kind_icon,
    get_take_kind_name,
)

CLIP_WAVEFORM_HEIGHT = 110
_END_TOLERANCE_SECONDS = 0.05  # a play from just before the end starts the clip again


class ClipBlock(QFrame):
    """A clip (rush path + row in its transcript) with its waveform, controller, kind and text."""

    kind_chosen = Signal(object)  # TakeKind or None
    unlink_requested = Signal()
    move_requested = Signal()  # "Move to another line…": the tab asks which dialog
    text_edited = Signal(str)
    times_changed = Signal(float, float)  # the clip trimmed or extended: (start, end) in seconds
    gain_changed = Signal(object, bool)  # (the rush's new RushGain, is the change finished)
    playback_started = Signal()  # the tab pauses the other clips
    activated = Signal()  # the user acted on this clip: Space now plays / pauses it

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
        super().__init__()
        set_style_role(self, "card")
        self.rush_path = rush_path
        self.row = row
        self.segment = segment
        self._build_header(clip_marks.kind)
        self.waveform_view = WaveformView()
        self.waveform_view.setFixedHeight(CLIP_WAVEFORM_HEIGHT)
        self.transport_bar = TransportBar()
        self.text_field = QLineEdit(segment.text)
        self.text_field.editingFinished.connect(self._on_text_edited)
        self.playback = AudioPlayback(self)
        self.volume_note_label = QLabel()
        set_text_role(self.volume_note_label, "muted")
        self.volume = AudioVolume(self.waveform_view, self.playback, self.volume_note_label)
        self.volume.set_gain(rush_gain)
        self.volume.gain_changed.connect(self.gain_changed)
        self._is_loaded = waveform_peaks is not None
        self._build_layout()
        self._connect_parts()
        if waveform_peaks is not None:
            self.waveform_view.show_peaks(waveform_peaks, duration_seconds)
            self.waveform_view.show_clip(segment.start_seconds, segment.end_seconds)
            self.transport_bar.set_duration(segment.end_seconds - segment.start_seconds)
            self.playback.load(rush_path)
            self.playback.seek(segment.start_seconds)
        self.waveform_view.setVisible(self._is_loaded)
        self.transport_bar.setVisible(self._is_loaded)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def toggle_play_pause(self) -> None:
        """Play the clip (from its start, unless paused inside it), or pause."""
        if not self._is_loaded:
            return
        if not self.playback.is_playing():
            position = self.playback.get_position_seconds()
            is_inside_clip = self.segment.start_seconds <= position < self.segment.end_seconds - _END_TOLERANCE_SECONDS
            if not is_inside_clip:
                self.playback.seek(self.segment.start_seconds)
        self.playback.toggle_play_pause()

    def pause(self) -> None:
        self.playback.pause()

    def release(self) -> None:
        self.playback.unload()

    def get_chosen_kind(self) -> TakeKind | None:
        """The kind whose button is down (the group is not exclusive, so Qt's checkedButton() does not tell)."""
        for kind_index, take_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            if self.kind_buttons.button(kind_index).isChecked():
                return take_kind
        return None

    def retranslate(self) -> None:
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
        self.volume.retranslate()
        if not self._is_loaded:
            self.times_label.setText(self.times_label.text() + "  " + self.tr("(the rush is still loading)"))

    def _build_header(self, take_kind: TakeKind | None) -> None:
        self.file_name_label = QLabel(self.rush_path.name)
        self.file_name_label.setToolTip(str(self.rush_path))
        set_text_role(self.file_name_label, "section")
        self.times_label = QLabel()
        set_text_role(self.times_label, "muted")
        self.times_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )  # to copy them
        self.kind_buttons = QButtonGroup(self)
        self.kind_buttons.setExclusive(False)  # a second click on the chosen kind clears it
        for kind_index, button_kind in enumerate(ALL_KINDS_IN_MENU_ORDER):
            kind_button = QToolButton()
            kind_button.setCheckable(True)
            kind_button.setAutoRaise(True)
            kind_button.setIcon(get_take_kind_icon(button_kind))
            kind_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            kind_button.setChecked(button_kind == take_kind)
            self.kind_buttons.addButton(kind_button, kind_index)
        self.kind_buttons.idClicked.connect(self._on_kind_clicked)
        self.unlink_button = QToolButton()
        self.unlink_button.setAutoRaise(True)
        self.unlink_button.clicked.connect(self.unlink_requested)
        self.move_button = QToolButton()
        self.move_button.setAutoRaise(True)
        self.move_button.clicked.connect(self.move_requested)

    def _build_layout(self) -> None:
        # The header wraps when the takes column is narrow: never a width that cuts the card.
        header_row = QWidget()
        header_layout = FlowLayout(header_row, SPACING_S, SPACING_S)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(self.file_name_label)
        header_layout.addWidget(self.times_label)
        header_layout.addWidget(self.volume_note_label)
        for kind_button in self.kind_buttons.buttons():
            header_layout.addWidget(kind_button)
        header_layout.addWidget(self.unlink_button)
        header_layout.addWidget(self.move_button)
        block_layout = QVBoxLayout(self)
        block_layout.setContentsMargins(SPACING_M, SPACING_S, SPACING_M, SPACING_M)
        block_layout.setSpacing(SPACING_S)
        block_layout.addWidget(header_row)
        block_layout.addWidget(self.waveform_view)
        block_layout.addWidget(self.transport_bar)
        block_layout.addWidget(self.text_field)

    def _connect_parts(self) -> None:
        self.playback.position_changed.connect(self._on_position_changed)
        self.playback.playing_changed.connect(self._on_playing_changed)
        self.waveform_view.seek_requested.connect(self.playback.seek)
        self.waveform_view.seek_requested.connect(self.activated)
        self.waveform_view.clip_edges_changed.connect(self._on_clip_edges_changed)
        self.waveform_view.context_menu_requested.connect(self._show_waveform_menu)
        transport_bar = self.transport_bar
        transport_bar.play_pause_clicked.connect(self.toggle_play_pause)
        transport_bar.stop_clicked.connect(self._stop_at_clip_start)
        transport_bar.zoom_in_clicked.connect(self.waveform_view.zoom_in)
        transport_bar.zoom_out_clicked.connect(self.waveform_view.zoom_out)
        transport_bar.fit_clicked.connect(self._show_clip_again)
        transport_bar.time_code_entered.connect(self._go_to_clip_time)
        for button_signal in (transport_bar.play_pause_clicked, transport_bar.stop_clicked):
            button_signal.connect(self.activated)

    def build_waveform_menu(self) -> QMenu:
        """The clip waveform's right-click menu: reset the volume of the clip or of the whole rush."""
        waveform_menu = QMenu(self)
        self.volume.add_reset_entries(waveform_menu, self.waveform_view.get_clip_band(), is_clip=True)
        return waveform_menu

    def _show_waveform_menu(self, global_position: QPoint) -> None:
        waveform_menu = self.build_waveform_menu()
        waveform_menu.exec(global_position)
        waveform_menu.deleteLater()

    def _stop_at_clip_start(self) -> None:
        self.playback.pause()
        self.playback.seek(self.segment.start_seconds)

    def _go_to_clip_time(self, clip_seconds: float) -> None:
        """A time typed in the clip's time code: counted from the clip's start, like the one shown."""
        self.playback.seek(self.segment.start_seconds + clip_seconds)
        self.activated.emit()

    def _show_clip_again(self) -> None:
        """ "Whole file" in a clip block: the whole clip, with its margins."""
        self.waveform_view.show_clip(self.segment.start_seconds, self.segment.end_seconds)

    def _on_position_changed(self, seconds: float) -> None:
        """The clip plays alone: at its end, the playback stops and goes back to its start."""
        if self.playback.is_playing() and seconds >= self.segment.end_seconds:
            self._stop_at_clip_start()
            return
        self.transport_bar.set_position(max(0.0, seconds - self.segment.start_seconds))
        self.waveform_view.set_playhead(seconds, self.playback.is_playing())

    def _on_playing_changed(self, is_playing: bool) -> None:
        self.transport_bar.set_playing(is_playing)
        if is_playing:
            self.playback_started.emit()
            self.activated.emit()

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
