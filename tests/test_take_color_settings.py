"""Settings ▸ General ▸ Take colors: one row while shared, a row per feature otherwise; a pick saves the color where
its feature reads it, Reset gives the defaults back, and a change made elsewhere is shown at once."""

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
from easy_saga.ui.application.take_color_settings import TakeColorSettings
from easy_saga.ui.common.montage_settings import read_montage_colors, save_montage_color
from easy_saga.ui.common.take_colors import TakeColorFeature, read_take_color

RUSHES, MONTAGE = TakeColorFeature.RUSHES, TakeColorFeature.MONTAGE


def _build_settings(qtbot) -> TakeColorSettings:
    take_color_settings = TakeColorSettings()
    qtbot.addWidget(take_color_settings)
    return take_color_settings


def _shown_rows(take_color_settings):
    return [feature for feature, row in take_color_settings.rows.items() if not row.isHidden()]


def test_shared_one_row_of_every_kind_and_unchecked_a_row_per_feature(qtbot):
    take_color_settings = _build_settings(qtbot)
    assert take_color_settings.shared_check_box.isChecked()
    assert _shown_rows(take_color_settings) == [None]
    assert len(take_color_settings.rows[None].swatches) == len(TakeKind)
    assert take_color_settings.rows[None].swatches[TakeKind.GOOD].text() == "Good take"

    take_color_settings.shared_check_box.setChecked(False)

    assert _shown_rows(take_color_settings) == [RUSHES, MONTAGE]
    assert list(take_color_settings.rows[MONTAGE].swatches) == [TakeKind.GOOD, TakeKind.BAD, TakeKind.IMPROVISATION]


def test_a_color_picked_in_a_features_row_is_that_features_only_and_reset_gives_the_default(qtbot):
    take_color_settings = _build_settings(qtbot)
    take_color_settings.shared_check_box.setChecked(False)
    montage_row = take_color_settings.rows[MONTAGE]

    montage_row.swatches[TakeKind.BAD].color_menu.color_chosen.emit("#101010")

    assert read_montage_colors().bad_track == "#101010"
    assert read_take_color(TakeKind.BAD, RUSHES) == DEFAULT_TAKE_KIND_COLORS[TakeKind.BAD]
    montage_row.reset_button.click()
    assert read_montage_colors().bad_track == DEFAULT_TAKE_KIND_COLORS[TakeKind.BAD]


def test_a_take_color_changed_in_the_montage_tab_is_shown_here_at_once(qtbot):
    take_color_settings = _build_settings(qtbot)

    save_montage_color("good_track", "#0a0b0c")  # what the Montage tab's swatch saves

    assert take_color_settings.rows[None].swatches[TakeKind.GOOD].toolTip() == "#0a0b0c"
    assert read_take_color(TakeKind.GOOD, RUSHES) == "#0a0b0c"  # shared: Rushes' too
