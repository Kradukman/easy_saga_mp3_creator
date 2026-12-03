"""The montage's clip margin, fades, sound design, colors and Reaper tidying choices, application settings."""

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.montage_model import MontageColors, TakesLayout
from easy_saga.core.episode.montage.reaper_project_tidying import TrackKind
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    read_is_kind_tidied,
    read_is_new_project_created_when_tidying,
    read_is_sound_design_added,
    read_is_take_kind_included,
    read_montage_colors,
    read_takes_layout,
    save_clip_fade_seconds,
    save_clip_margin_seconds,
    save_is_kind_tidied,
    save_is_new_project_created_when_tidying,
    save_is_sound_design_added,
    save_is_take_kind_included,
    save_montage_color,
    save_takes_layout,
)


def test_the_clip_margin_is_none_until_the_user_sets_one():
    assert read_clip_margin_seconds() == 0.0

    save_clip_margin_seconds(0.75)

    assert read_clip_margin_seconds() == 0.75


def test_the_fades_last_a_quarter_second_until_the_user_sets_them():
    assert read_clip_fade_seconds() == 0.25

    save_clip_fade_seconds(0.1)

    assert read_clip_fade_seconds() == 0.1


def test_the_sound_design_is_added_until_the_user_turns_it_off():
    assert read_is_sound_design_added()

    save_is_sound_design_added(False)

    assert not read_is_sound_design_added()


def test_the_colors_are_the_yellows_and_greens_until_the_user_changes_one():
    assert read_montage_colors() == MontageColors()

    save_montage_color("sound_folder", "#123456")

    assert read_montage_colors() == MontageColors(sound_folder="#123456")


def test_tidying_edits_the_original_until_the_user_chooses_a_new_project():
    assert not read_is_new_project_created_when_tidying()

    save_is_new_project_created_when_tidying(True)

    assert read_is_new_project_created_when_tidying()


def test_no_other_kind_is_tidied_until_the_user_checks_it():
    assert not any(read_is_kind_tidied(kind) for kind in TrackKind)

    save_is_kind_tidied(TrackKind.MUSIC, True)

    assert [kind for kind in TrackKind if read_is_kind_tidied(kind)] == [TrackKind.MUSIC]


def test_each_kind_of_take_has_its_folder_until_the_user_chooses_another_layout():
    assert read_takes_layout() == TakesLayout.FOLDER_PER_KIND
    save_takes_layout(TakesLayout.COLORED_CLIPS)
    assert read_takes_layout() == TakesLayout.COLORED_CLIPS


def test_plain_tracks_chosen_before_the_layouts_existed_are_kept():
    QSettings().setValue("montage/folder_per_take_kind", False)
    assert read_takes_layout() == TakesLayout.COLORED_CLIPS


def test_the_takes_are_placed_and_the_other_clips_left_out_until_the_user_chooses():
    assert read_is_take_kind_included(TakeKind.GOOD) and not read_is_take_kind_included(TakeKind.BLOOPER)
    save_is_take_kind_included(TakeKind.BLOOPER, True)
    save_is_take_kind_included(TakeKind.GOOD, False)
    assert read_is_take_kind_included(TakeKind.BLOOPER) and not read_is_take_kind_included(TakeKind.GOOD)


def test_the_other_kinds_colors_are_take_colors_too():
    save_montage_color("blooper_clip", "#123456")
    assert read_montage_colors().blooper_clip == "#123456"
