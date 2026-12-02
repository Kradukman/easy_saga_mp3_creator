"""The Montage feature's tabs: Before (the rough montage) first, then Ongoing (to come)."""

from easy_saga.ui.episode.montage.montage_section import BEFORE_VIEW, ONGOING_TAB_INDEX, ONGOING_VIEW, MontageSection
from easy_saga.ui.episode.montage.montage_tab import MontageInputs


def _build_section(qtbot) -> MontageSection:
    montage_section = MontageSection(lambda: MontageInputs("Episode 1", (), (), {}))
    qtbot.addWidget(montage_section)
    return montage_section


def test_before_holds_the_montage_generation_and_is_shown_first(qtbot):
    montage_section = _build_section(qtbot)
    buttons = montage_section.view_selector.view_buttons

    assert [button.text() for button in buttons.values()] == ["Before", "Ongoing"]
    assert buttons[BEFORE_VIEW].isChecked()
    assert montage_section.tab_pages.currentWidget() is montage_section.before_tab
    assert montage_section.before_tab.generate_button.text() == "Generate Reaper project…"


def test_ongoing_says_what_is_to_come(qtbot):
    montage_section = _build_section(qtbot)

    montage_section.view_selector.view_buttons[ONGOING_VIEW].click()

    assert montage_section.tab_pages.currentWidget() is montage_section.ongoing_tab
    assert montage_section.ongoing_tab.title_label.text() == "Ongoing montage"
    assert "To come" in montage_section.ongoing_tab.explanation_label.text()
    montage_section.show_tab(ONGOING_TAB_INDEX)
    assert montage_section.view_selector.view_buttons[ONGOING_VIEW].isChecked()
