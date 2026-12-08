"""Finish's choices on this computer: the quick lines grouped, and the user's thresholds over the file's."""

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.ui.common.finish_settings import (
    read_group_largest_lines,
    read_group_largest_seconds,
    read_is_grouping_quick_lines,
    read_timing_rules,
    save_group_largest_lines,
    save_group_largest_seconds,
)


def test_the_quick_lines_are_grouped_with_the_files_thresholds_until_the_user_sets_them(qapp):
    file_rules = get_configuration().finish.timing

    assert read_is_grouping_quick_lines()
    assert (read_group_largest_lines(), read_group_largest_seconds()) == (
        file_rules.group_largest_lines,
        file_rules.group_largest_seconds,
    )


def test_the_users_thresholds_win_within_the_files_limits(qapp):
    save_group_largest_lines(2)
    save_group_largest_seconds(99.0)

    rules = read_timing_rules()

    assert (rules.group_largest_lines, rules.group_largest_seconds) == (2, 10.0)  # 10 s: the largest allowed
    assert rules.reading_characters_per_second == get_configuration().finish.timing.reading_characters_per_second
