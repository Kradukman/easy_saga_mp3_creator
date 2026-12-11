"""The controller under a waveform (rush, clip, library sound): Play / Pause, Stop, zoom, time code, duration.

The time code is a field: type one (hh:mm:ss.mmm, mm:ss or seconds) and press Return to move the playhead there.
While it is being typed, the playback does not overwrite it; Escape or leaving it shows the current time again.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QLabel, QLineEdit, QPushButton

from easy_saga.audio.time_code import format_time_code, parse_time_code
from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role


class TransportBar(QFrame):
    """Buttons and times only: the rush block connects them to its playback and its waveform."""

    play_pause_clicked = Signal()
    stop_clicked = Signal()
    zoom_in_clicked = Signal()
    zoom_out_clicked = Signal()
    fit_clicked = Signal()
    time_code_entered = Signal(float)  # seconds typed in the time code (within the duration)

    def __init__(self) -> None:
        super().__init__()
        self._is_playing = False
        self._duration_seconds = 0.0
        self._position_seconds = 0.0
        self.play_pause_button = QPushButton()
        set_style_role(self.play_pause_button, "primary")
        self.stop_button = QPushButton()
        self.zoom_in_button = QPushButton()
        self.zoom_out_button = QPushButton()
        self.fit_button = QPushButton()
        self.time_code_field = self._build_time_code_field()
        self.duration_label = QLabel()
        set_text_role(self.duration_label, "muted")
        self.duration_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )  # to copy a time code
        self._build_layout()
        self._connect_buttons()
        self.set_position(0.0)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_playing(self, is_playing: bool) -> None:
        """Show the bar as playing or not (the play button's text and icon)."""
        self._is_playing = is_playing
        self.retranslate()

    def set_position(self, seconds: float) -> None:
        """Show the playhead's time, unless the user is typing one."""
        self._position_seconds = seconds
        if not self.time_code_field.hasFocus():
            self._show_position()

    def set_duration(self, seconds: float) -> None:
        """Show the file's length."""
        self._duration_seconds = seconds
        self.retranslate()

    def retranslate(self) -> None:
        self.play_pause_button.setText(self.tr("Pause") if self._is_playing else self.tr("Play"))
        self.play_pause_button.setToolTip(self.tr("Play or pause (Space)"))
        self.stop_button.setText(self.tr("Stop"))
        self.stop_button.setToolTip(self.tr("Stop and go back to the start"))
        self.zoom_in_button.setText(self.tr("Zoom in"))
        self.zoom_out_button.setText(self.tr("Zoom out"))
        self.fit_button.setText(self.tr("Whole file"))
        self.fit_button.setToolTip(self.tr("Show the whole file (the mouse wheel zooms too)"))
        self.duration_label.setText(self.tr("/ {0}").format(format_time_code(self._duration_seconds)))
        self.time_code_field.setAccessibleName(self.tr("Time code"))
        self.time_code_field.setToolTip(
            self.tr("Type a time code (hh:mm:ss.mmm, mm:ss or seconds), then Return to go there")
        )

    def _build_time_code_field(self) -> QLineEdit:
        """As wide as a time code; Return goes there, Escape gives up."""
        time_code_field = QLineEdit()
        time_code_field.setAcceptDrops(False)  # files dropped go to what holds the block
        time_code_field.setFixedWidth(time_code_field.fontMetrics().horizontalAdvance("00:00:00.0000") + 16)
        time_code_field.returnPressed.connect(self._on_time_code_entered)
        time_code_field.editingFinished.connect(self._show_position)  # Return, or the field left
        escape_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), time_code_field)
        escape_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        escape_shortcut.activated.connect(time_code_field.clearFocus)
        return time_code_field

    def _on_time_code_entered(self) -> None:
        """A valid time code moves the playhead (never past the end); any other text is replaced by the time."""
        typed_seconds = parse_time_code(self.time_code_field.text())
        if typed_seconds is not None:
            self._position_seconds = min(typed_seconds, self._duration_seconds)
            self.time_code_entered.emit(self._position_seconds)
        self.time_code_field.clearFocus()
        self._show_position()

    def _show_position(self) -> None:
        self.time_code_field.setText(format_time_code(self._position_seconds))

    def _build_layout(self) -> None:
        # Wraps when the block is narrow (a clip in the Characters tab): never a width that cuts the card.
        bar_layout = FlowLayout(self, SPACING_S, SPACING_S)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_widgets = (
            self.play_pause_button,
            self.stop_button,
            self.time_code_field,
            self.duration_label,
            self.zoom_in_button,
            self.zoom_out_button,
            self.fit_button,
        )
        for bar_widget in bar_widgets:
            bar_layout.addWidget(bar_widget)

    def _connect_buttons(self) -> None:
        self.play_pause_button.clicked.connect(self.play_pause_clicked)
        self.stop_button.clicked.connect(self.stop_clicked)
        self.zoom_in_button.clicked.connect(self.zoom_in_clicked)
        self.zoom_out_button.clicked.connect(self.zoom_out_clicked)
        self.fit_button.clicked.connect(self.fit_clicked)
