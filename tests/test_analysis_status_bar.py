"""The status row of a rush analysis: status, one action button, progress."""

from easy_saga.ui.episode.rushes.analysis_status_bar import AnalysisStatusBar


def _build_bar(qtbot):
    status_bar = AnalysisStatusBar()
    qtbot.addWidget(status_bar)
    status_bar.show()
    return status_bar


def test_the_action_button_shows_only_with_a_text_and_tells_when_clicked(qtbot):
    status_bar = _build_bar(qtbot)
    status_bar.show_status("Not analysed yet", "Analyse", "Find the words", can_act=False)
    assert status_bar.status_label.text() == "Not analysed yet"
    assert status_bar.action_button.isVisible() and not status_bar.action_button.isEnabled()
    assert status_bar.action_button.toolTip() == "Find the words"

    status_bar.show_status("Analysed", "")
    assert not status_bar.action_button.isVisible()

    status_bar.show_status("Analysed", "Find again")
    with qtbot.waitSignal(status_bar.action_clicked):
        status_bar.action_button.click()


def test_the_progress_is_a_percentage_or_busy(qtbot):
    status_bar = _build_bar(qtbot)
    assert not status_bar.progress_bar.isVisible()
    status_bar.set_progress_visible(True)
    status_bar.show_progress(40)
    assert (status_bar.progress_bar.maximum(), status_bar.progress_bar.value()) == (100, 40)
    status_bar.show_progress(None)
    assert status_bar.progress_bar.maximum() == 0  # busy: the bar moves without a value


def test_the_settings_link_asks_for_the_settings(qtbot):
    status_bar = _build_bar(qtbot)
    status_bar.show_status('No model: <a href="settings">Tools ▸ Rush analysis…</a>', "")
    with qtbot.waitSignal(status_bar.settings_requested):
        status_bar.status_label.linkActivated.emit("settings")
