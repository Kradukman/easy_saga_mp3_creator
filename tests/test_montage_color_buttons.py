"""The montage's color swatches and their rows: a color from the menu is saved and shown, Reset gives the defaults back
(also to the swatches placed outside the row)."""

from easy_saga.core.episode.montage.montage_model import MontageColors
from easy_saga.ui.common.montage_color_buttons import MontageColorButtons, MontageColorSwatch
from easy_saga.ui.common.montage_settings import read_montage_colors, save_montage_color


def test_a_color_chosen_in_a_swatch_menu_is_saved_shown_and_announced(qtbot):
    swatch = MontageColorSwatch("bad_track")
    qtbot.addWidget(swatch)
    assert swatch.toolTip() == MontageColors().bad_track

    with qtbot.waitSignal(swatch.color_changed):
        swatch.color_menu.color_chosen.emit("#ff0000")

    assert read_montage_colors().bad_track == "#ff0000"
    assert read_montage_colors().good_track == MontageColors().good_track  # the others unchanged
    assert swatch.toolTip() == "#ff0000" and swatch.color_menu.current_color == "#ff0000"


def test_a_row_shows_its_colors_with_their_labels_and_announces_a_change(qtbot):
    color_buttons = MontageColorButtons(("sound_track", "sound_folder"))
    qtbot.addWidget(color_buttons)
    assert [label.text() for label in color_buttons.labels.values()] == ["Tracks:", "Folders:"]

    with qtbot.waitSignal(color_buttons.colors_changed):
        color_buttons.swatches["sound_folder"].color_menu.color_chosen.emit("#00ff00")

    assert read_montage_colors().sound_folder == "#00ff00"


def test_reset_gives_back_the_defaults_of_the_row_and_of_its_other_swatches_only(qtbot):
    good_swatch = MontageColorSwatch("good_track")
    color_buttons = MontageColorButtons(("character_folder",), other_swatches=(good_swatch,))
    qtbot.addWidget(color_buttons)
    qtbot.addWidget(good_swatch)
    for color_name in ("good_track", "character_folder", "sound_track"):
        save_montage_color(color_name, "#123456")

    with qtbot.waitSignal(color_buttons.colors_changed):
        color_buttons.reset_button.click()

    saved_colors = read_montage_colors()
    assert (saved_colors.good_track, saved_colors.character_folder) == (
        MontageColors().good_track,
        MontageColors().character_folder,
    )
    assert saved_colors.sound_track == "#123456"
    assert good_swatch.toolTip() == MontageColors().good_track


def test_a_color_changed_elsewhere_is_shown_when_asked_also_on_the_other_swatches(qtbot):
    improvisation_swatch = MontageColorSwatch("improvisation_track")
    color_buttons = MontageColorButtons(("character_folder",), other_swatches=(improvisation_swatch,))
    qtbot.addWidget(color_buttons)
    qtbot.addWidget(improvisation_swatch)
    save_montage_color("character_folder", "#00ff00")
    save_montage_color("improvisation_track", "#0000ff")

    color_buttons.show_saved_colors()

    assert color_buttons.swatches["character_folder"].toolTip() == "#00ff00"
    assert improvisation_swatch.toolTip() == "#0000ff"
