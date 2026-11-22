"""The montage's clip margin, an application setting."""

from easy_saga.ui.common.montage_settings import read_clip_margin_seconds, save_clip_margin_seconds


def test_the_clip_margin_is_none_until_the_user_sets_one():
    assert read_clip_margin_seconds() == 0.0

    save_clip_margin_seconds(0.75)

    assert read_clip_margin_seconds() == 0.75
