"""Tests for the similar names review: answers with the mouse or with the keyboard."""

from PySide6.QtCore import Qt

from easy_saga.core.episode.script.character_suggestions import NameSimilarityVerdict, SimilarNamePair
from easy_saga.ui.common.similar_names_panel import SimilarNamesPanel

SIMILAR_PAIRS = [
    SimilarNamePair("Coquelicod", 40, "Coquelicot", 1, NameSimilarityVerdict.KNOWN_ELSEWHERE, 0, "Episode 1"),
    SimilarNamePair("Dupont", 12, "Dupond", 1, NameSimilarityVerdict.TYPO, 0),
]


def _build_panel(qtbot) -> SimilarNamesPanel:
    panel = SimilarNamesPanel()
    qtbot.addWidget(panel)
    panel.set_similar_pairs(SIMILAR_PAIRS)
    panel.show()
    return panel


def test_arrows_and_return_answer_same_character(qtbot):
    panel = _build_panel(qtbot)
    panel.focus_first_pair()

    qtbot.keyClick(panel.focusWidget(), Qt.Key.Key_Down)
    with qtbot.waitSignal(panel.merge_requested) as merge_signal:
        qtbot.keyClick(panel.focusWidget(), Qt.Key.Key_Return)

    assert merge_signal.args == ["Dupond", "Dupont"]  # variant, kept name


def test_after_an_answer_the_next_suggestion_has_the_focus(qtbot):
    panel = _build_panel(qtbot)
    panel.focus_first_pair()
    panel.merge_requested.connect(lambda _variant, _kept: panel.set_similar_pairs(SIMILAR_PAIRS[1:]))

    qtbot.keyClick(panel.focusWidget(), Qt.Key.Key_Return)

    with qtbot.waitSignal(panel.merge_requested) as merge_signal:
        qtbot.keyClick(panel.focusWidget(), Qt.Key.Key_Return)
    assert merge_signal.args == ["Dupond", "Dupont"]


def test_a_merge_known_from_another_episode_says_so(qtbot):
    panel = _build_panel(qtbot)

    names_label_text = panel.layout().itemAt(0).widget().layout().itemAt(0).widget().text()
    assert "same character in Episode 1" in names_label_text
