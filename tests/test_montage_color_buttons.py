"""The montage's color buttons: a color from the menu is saved and shown, Reset gives the defaults back."""

from easy_saga.core.episode.montage.montage_plan import MontageColors
from easy_saga.ui.common.montage_color_buttons import MontageColorButtons
from easy_saga.ui.common.montage_settings import read_montage_colors, save_montage_color


def _build_buttons(qtbot) -> MontageColorButtons:
    color_buttons = MontageColorButtons("character_track", "character_folder")
    qtbot.addWidget(color_buttons)
    return color_buttons


def test_a_color_chosen_in_the_menu_is_saved_shown_and_announced(qtbot):
    color_buttons = _build_buttons(qtbot)
    assert color_buttons.track_button.toolTip() == MontageColors().character_track

    with qtbot.waitSignal(color_buttons.colors_changed):
        color_buttons.track_menu.color_chosen.emit("#ff0000")

    assert read_montage_colors().character_track == "#ff0000"
    assert read_montage_colors().character_folder == MontageColors().character_folder  # the other one unchanged
    assert color_buttons.track_button.toolTip() == "#ff0000"
    assert color_buttons.track_menu.current_color == "#ff0000"


def test_reset_saves_the_default_colors_of_its_group_only(qtbot):
    color_buttons = _build_buttons(qtbot)
    for color_name in ("character_track", "character_folder", "sound_track"):
        save_montage_color(color_name, "#123456")

    color_buttons.reset_button.click()

    saved_colors = read_montage_colors()
    assert (saved_colors.character_track, saved_colors.character_folder) == (
        MontageColors().character_track,
        MontageColors().character_folder,
    )
    assert saved_colors.sound_track == "#123456"


def test_a_color_changed_elsewhere_is_shown_when_asked(qtbot):
    color_buttons = _build_buttons(qtbot)
    save_montage_color("character_folder", "#00ff00")

    color_buttons.show_saved_colors()

    assert color_buttons.folder_button.toolTip() == "#00ff00"
    assert color_buttons.tracks_label.text() == "Tracks:" and color_buttons.reset_button.text() == "Reset"
