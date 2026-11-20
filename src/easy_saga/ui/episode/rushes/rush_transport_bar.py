"""The controller under a rush's waveform: Play / Pause, Stop, zoom buttons, the time code and the duration."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from easy_saga.audio.time_code import format_time_code
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role


class RushTransportBar(QFrame):
    """Buttons and times only: the rush block connects them to its playback and its waveform."""

    play_pause_clicked = Signal()
    stop_clicked = Signal()
    zoom_in_clicked = Signal()
    zoom_out_clicked = Signal()
    fit_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._is_playing = False
        self._duration_seconds = 0.0
        self.play_pause_button = QPushButton()
        set_style_role(self.play_pause_button, "primary")
        self.stop_button = QPushButton()
        self.zoom_in_button = QPushButton()
        self.zoom_out_button = QPushButton()
        self.fit_button = QPushButton()
        self.time_code_label = QLabel()
        self.duration_label = QLabel()
        set_text_role(self.duration_label, "muted")
        self._build_layout()
        self._connect_buttons()
        self.set_position(0.0)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_playing(self, is_playing: bool) -> None:
        self._is_playing = is_playing
        self.retranslate()

    def set_position(self, seconds: float) -> None:
        self.time_code_label.setText(format_time_code(seconds))

    def set_duration(self, seconds: float) -> None:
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

    def _build_layout(self) -> None:
        bar_layout = QHBoxLayout(self)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_layout.setSpacing(SPACING_S)
        for button in (self.play_pause_button, self.stop_button):
            bar_layout.addWidget(button)
        bar_layout.addWidget(self.time_code_label)
        bar_layout.addWidget(self.duration_label)
        bar_layout.addStretch(1)
        for button in (self.zoom_in_button, self.zoom_out_button, self.fit_button):
            bar_layout.addWidget(button)

    def _connect_buttons(self) -> None:
        self.play_pause_button.clicked.connect(self.play_pause_clicked)
        self.stop_button.clicked.connect(self.stop_clicked)
        self.zoom_in_button.clicked.connect(self.zoom_in_clicked)
        self.zoom_out_button.clicked.connect(self.zoom_out_clicked)
        self.fit_button.clicked.connect(self.fit_clicked)
