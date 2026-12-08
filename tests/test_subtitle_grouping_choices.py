"""The grouping choices of the SRT, shown in Finish ▸ SRT Analysis and Settings ▸ Finish: one value, saved at once."""

from easy_saga.ui.common.finish_settings import (
    read_group_largest_lines,
    read_is_grouping_quick_lines,
    save_group_largest_seconds,
)
from easy_saga.ui.common.subtitle_grouping_choices import SubtitleGroupingChoices


def _build(qtbot) -> SubtitleGroupingChoices:
    choices = SubtitleGroupingChoices()
    qtbot.addWidget(choices)
    return choices


def test_each_change_is_saved_at_once_and_the_thresholds_follow_the_check_box(qtbot):
    choices = _build(qtbot)

    choices.lines_spin_box.setValue(2)
    with qtbot.waitSignal(choices.choices_changed):
        choices.group_check_box.setChecked(False)

    assert read_group_largest_lines() == 2
    assert not read_is_grouping_quick_lines()
    assert not choices.lines_spin_box.isEnabled() and not choices.seconds_spin_box.isEnabled()


def test_a_choice_made_in_the_other_place_is_shown_again(qtbot):
    choices, other_place = _build(qtbot), _build(qtbot)

    other_place.group_check_box.setChecked(False)
    save_group_largest_seconds(2.5)
    choices.show_saved_choices()

    assert not choices.group_check_box.isChecked()
    assert choices.seconds_spin_box.value() == 2.5
