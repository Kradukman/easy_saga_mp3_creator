"""The transcript panel of a rush: its state, its status and its progress."""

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
