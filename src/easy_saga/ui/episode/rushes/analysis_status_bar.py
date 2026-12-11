"""The status row of a rush analysis (its transcript, its voices), one way: what it is doing, a link to the settings
when a model is missing, one action button (Analyse, Cancel, Find again…), and a progress bar while it runs.

The panel decides the texts from its state; the bar shows them.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.theme.spacing import SPACING_S


class AnalysisStatusBar(QWidget):
    """The status row of a rush analysis: what it does, a settings link, one action button and a progress bar."""

    settings_requested = Signal()  # the link of the status ("Tools ▸ Rush analysis…")
    action_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.status_label = build_hint_label()
        self.status_label.linkActivated.connect(lambda _link: self.settings_requested.emit())
        self.action_button = QPushButton()
        self.action_button.clicked.connect(self.action_clicked)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)  # the status says the percentage
        self.progress_bar.setVisible(False)
        status_layout = QHBoxLayout()
        status_layout.setSpacing(SPACING_S)
        status_layout.addWidget(self.status_label, stretch=1)
        status_layout.addWidget(self.action_button)
        bar_layout = QVBoxLayout(self)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_layout.setSpacing(SPACING_S)
        bar_layout.addLayout(status_layout)
        bar_layout.addWidget(self.progress_bar)

    def show_status(self, status_text: str, action_text: str, action_tooltip: str = "", can_act: bool = True) -> None:
        """No action text: no button."""
        self.status_label.setText(status_text)
        self.action_button.setText(action_text)
        self.action_button.setVisible(bool(action_text))
        self.action_button.setEnabled(can_act)
        self.action_button.setToolTip(action_tooltip)

    def show_progress(self, percent_done: int | None) -> None:
        """`percent_done` None: busy, the bar moves without a value."""
        if percent_done is None:
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(percent_done)

    def set_progress_visible(self, is_visible: bool) -> None:
        """Show or hide the progress bar."""
        self.progress_bar.setVisible(is_visible)
