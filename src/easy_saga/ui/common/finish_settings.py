"""Finish's choices kept on this computer: the quick lines of the SRT grouped or not, and how (Finish ▸ SRT Analysis
and Settings ▸ Finish: one value, shown in both, like `montage_settings.py`).

The two thresholds are the configuration file's (finish.toml [timing]) until the user sets them here; the user's choice
wins, kept within the file's limits.
"""

from dataclasses import fields, replace

from PySide6.QtCore import QSettings

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import TimingRules

GROUP_QUICK_LINES_SETTING = "finish/group_quick_lines"
GROUP_LARGEST_LINES_SETTING = "finish/group_largest_lines"
GROUP_LARGEST_SECONDS_SETTING = "finish/group_largest_seconds"


def read_is_grouping_quick_lines() -> bool:
    """Whether the SRT groups the quick lines (on until the user turns it off)."""
    return QSettings().value(GROUP_QUICK_LINES_SETTING, True, bool)


def save_is_grouping_quick_lines(is_grouping: bool) -> None:
    """Save whether quick lines are grouped in one subtitle."""
    QSettings().setValue(GROUP_QUICK_LINES_SETTING, is_grouping)


def read_group_largest_lines() -> int:
    """At most this many lines in a group (the configuration's until the user sets it)."""
    default = get_configuration().finish.timing.group_largest_lines
    return int(_clamp("group_largest_lines", QSettings().value(GROUP_LARGEST_LINES_SETTING, default, int)))


def save_group_largest_lines(line_count: int) -> None:
    """Save the most lines a grouped subtitle holds."""
    QSettings().setValue(GROUP_LARGEST_LINES_SETTING, line_count)


def read_group_largest_seconds() -> float:
    """The lines of a group start within this many seconds of the first (the configuration's until the user sets it)."""
    default = get_configuration().finish.timing.group_largest_seconds
    return _clamp("group_largest_seconds", QSettings().value(GROUP_LARGEST_SECONDS_SETTING, default, float))


def save_group_largest_seconds(seconds: float) -> None:
    """Save the longest a grouped subtitle lasts."""
    QSettings().setValue(GROUP_LARGEST_SECONDS_SETTING, seconds)


def read_timing_rules() -> TimingRules:
    """The configuration's timing rules with the user's grouping thresholds."""
    return replace(
        get_configuration().finish.timing,
        group_largest_lines=read_group_largest_lines(),
        group_largest_seconds=read_group_largest_seconds(),
    )


def get_limits(field_name: str) -> tuple[float, float]:
    """The smallest and largest value a timing rule may take (the configuration's limits)."""
    rule_field = next(rule_field for rule_field in fields(TimingRules) if rule_field.name == field_name)
    return rule_field.metadata["smallest"], rule_field.metadata["largest"]


def _clamp(field_name: str, value: float) -> float:
    smallest, largest = get_limits(field_name)
    return min(max(value, smallest), largest)
