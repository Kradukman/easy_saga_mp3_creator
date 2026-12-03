"""The take colors: one set shared by every feature (by default), or each feature's own; every change announced."""

from PySide6.QtCore import QSettings

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
from easy_saga.ui.common.take_colors import (
    TakeColorFeature,
    get_take_colors_notifier,
    list_feature_kinds,
    read_are_take_colors_shared,
    read_take_color,
    reset_take_colors,
    save_are_take_colors_shared,
    save_take_color,
)

RUSHES, MONTAGE = TakeColorFeature.RUSHES, TakeColorFeature.MONTAGE


def test_shared_by_default_a_color_changed_for_one_feature_is_every_features():
    assert read_are_take_colors_shared()
    assert read_take_color(TakeKind.GOOD, RUSHES) == DEFAULT_TAKE_KIND_COLORS[TakeKind.GOOD]

    save_take_color(TakeKind.GOOD, "#010203", MONTAGE)

    assert read_take_color(TakeKind.GOOD, RUSHES) == "#010203"
    assert read_take_color(TakeKind.GOOD) == "#010203"


def test_not_shared_each_feature_keeps_its_own_and_sharing_again_shows_the_shared_set():
    save_take_color(TakeKind.BAD, "#aaaaaa")  # the shared set
    save_are_take_colors_shared(False)

    save_take_color(TakeKind.BAD, "#111111", RUSHES)
    save_take_color(TakeKind.BAD, "#222222", MONTAGE)

    assert (read_take_color(TakeKind.BAD, RUSHES), read_take_color(TakeKind.BAD, MONTAGE)) == ("#111111", "#222222")
    save_are_take_colors_shared(True)
    assert (read_take_color(TakeKind.BAD, RUSHES), read_take_color(TakeKind.BAD, MONTAGE)) == ("#aaaaaa", "#aaaaaa")


def test_a_montage_color_chosen_before_sharing_is_where_the_shared_set_starts():
    QSettings().setValue("montage/colors/improvisation_track", "#abcdef")  # saved by an older version

    assert read_take_color(TakeKind.IMPROVISATION, RUSHES) == "#abcdef"


def test_every_change_is_announced_and_reset_gives_the_defaults_back(qtbot):
    with qtbot.waitSignal(get_take_colors_notifier().colors_changed):
        save_take_color(TakeKind.OUTTAKE, "#333333", RUSHES)
    with qtbot.waitSignal(get_take_colors_notifier().colors_changed):
        reset_take_colors(RUSHES)

    assert read_take_color(TakeKind.OUTTAKE, RUSHES) == DEFAULT_TAKE_KIND_COLORS[TakeKind.OUTTAKE]


def test_rushes_and_the_montage_show_every_kind():
    assert set(list_feature_kinds(RUSHES)) == set(TakeKind) == set(list_feature_kinds(None))
    assert set(list_feature_kinds(MONTAGE)) == set(TakeKind)  # a track per rush places them all


def test_the_montages_own_color_of_another_kind_is_kept_apart():
    save_are_take_colors_shared(False)
    save_take_color(TakeKind.BLOOPER, "#123456", MONTAGE)

    assert read_take_color(TakeKind.BLOOPER, MONTAGE) == "#123456"
    assert read_take_color(TakeKind.BLOOPER, RUSHES) != "#123456"
