"""The montage's clip margin and fades, application settings."""

from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    save_clip_fade_seconds,
    save_clip_margin_seconds,
)


def test_the_clip_margin_is_none_until_the_user_sets_one():
    assert read_clip_margin_seconds() == 0.0

    save_clip_margin_seconds(0.75)

    assert read_clip_margin_seconds() == 0.75


def test_the_fades_last_a_quarter_second_until_the_user_sets_them():
    assert read_clip_fade_seconds() == 0.25

    save_clip_fade_seconds(0.1)

    assert read_clip_fade_seconds() == 0.1
