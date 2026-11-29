"""The transcript panel of a rush: its state, its status and its progress."""

from PySide6.QtWidgets import QWidget

from easy_saga.ui.episode.rushes.rush_transcript_panel import (
    RushTranscriptPanel,
)


def test_the_bar_is_busy_while_the_model_loads(qtbot):
    panel = RushTranscriptPanel()
    qtbot.addWidget(panel)

    panel.show_transcribing(None)  # started: no progress known yet

    assert panel.progress_bar.maximum() == 0  # busy, no value
    assert not panel.progress_bar.isHidden()
    assert panel.status_label.text() == "Loading the speech model…"


def test_a_part_added_below_the_status_comes_before_the_lines(qtbot):
    panel = RushTranscriptPanel()
    qtbot.addWidget(panel)
    voices_part = QWidget()

    panel.add_below_status(voices_part)

    panel_layout = panel.layout()
    status_index = panel_layout.indexOf(panel.status_bar)
    assert panel_layout.indexOf(voices_part) == status_index + 1
    assert panel_layout.indexOf(panel.transcript_view) > panel_layout.indexOf(voices_part)
