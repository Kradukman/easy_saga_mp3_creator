"""Settings…: its tabs, and the General tab's rows the window does not apply itself."""

from easy_saga.ui.common.audio_block import JUMP_IN_PERCENT, JUMP_IN_SECONDS, read_jump_unit, read_jump_value
from easy_saga.ui.common.finish_settings import save_is_grouping_quick_lines
from easy_saga.core.episode.montage.montage_model import PlacesLayout
from easy_saga.ui.application.settings_dialog import GENERAL_TAB_INDEX, MONTAGE_TAB_INDEX, SettingsDialog
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.common.montage_settings import (
    read_clip_fade_seconds,
    read_clip_margin_seconds,
    read_is_new_project_created_when_tidying,
    read_is_sound_design_added,
    read_montage_colors,
    save_is_new_project_created_when_tidying,
    save_is_sound_design_added,
    save_montage_color,
    save_places_layout,
)
from main_window_fixtures import (
    _build_window,
)


def _build_dialog(qtbot) -> SettingsDialog:
    settings_dialog = SettingsDialog(ShortcutRegistry())
    qtbot.addWidget(settings_dialog)
    return settings_dialog


def test_the_montage_row_sets_the_clip_margin_and_shows_it_again(qtbot):
    settings_dialog = _build_dialog(qtbot)
    margin_spin_box = settings_dialog.clip_margin_spin_box
    assert settings_dialog.settings_tabs.widget(MONTAGE_TAB_INDEX).isAncestorOf(margin_spin_box)
    assert not settings_dialog.settings_tabs.widget(GENERAL_TAB_INDEX).isAncestorOf(margin_spin_box)
    assert (settings_dialog.settings_tabs.tabText(MONTAGE_TAB_INDEX), settings_dialog.clip_margin_label.text()) == (
        "Edit and Mix",
        "Clip margin:",
    )
    assert (margin_spin_box.minimum(), margin_spin_box.maximum(), margin_spin_box.suffix()) == (0.0, 5.0, " s")
    assert margin_spin_box.value() == 0.0

    margin_spin_box.setValue(0.5)

    assert read_clip_margin_seconds() == 0.5
    assert _build_dialog(qtbot).clip_margin_spin_box.value() == 0.5  # read back by the next window


def test_the_montage_row_sets_the_fades_and_shows_them_again(qtbot):
    settings_dialog = _build_dialog(qtbot)
    fade_spin_box = settings_dialog.clip_fade_spin_box
    assert settings_dialog.clip_fade_label.text() == "Fades:"
    assert (fade_spin_box.minimum(), fade_spin_box.maximum(), fade_spin_box.value()) == (0.0, 2.0, 0.25)

    fade_spin_box.setValue(0.6)

    assert read_clip_fade_seconds() == 0.6
    assert _build_dialog(qtbot).clip_fade_spin_box.value() == 0.6


def test_the_montage_row_turns_the_sound_design_off_and_shows_a_change_made_in_the_montage_tab(qtbot):
    settings_dialog = _build_dialog(qtbot)
    sound_design_check_box = settings_dialog.sound_design_check_box
    assert sound_design_check_box.text() == "Add the sound design"
    assert sound_design_check_box.isChecked()

    sound_design_check_box.setChecked(False)
    assert not read_is_sound_design_added()

    save_is_sound_design_added(True)  # checked again in the Montage tab
    settings_dialog.show_choices("en", "system")
    assert sound_design_check_box.isChecked()


def test_the_tidying_choice_is_set_here_and_follows_a_change_made_in_the_ongoing_tab(qtbot):
    settings_dialog = _build_dialog(qtbot)
    tidying_combo = settings_dialog.tidying_combo
    assert settings_dialog.tidying_label.text() == "Tidying a Reaper project:"
    assert [tidying_combo.itemText(index) for index in range(2)] == [
        "Edit the original project",
        "Create a new project",
    ]
    assert tidying_combo.currentIndex() == 0

    tidying_combo.activated.emit(1)
    assert read_is_new_project_created_when_tidying()

    save_is_new_project_created_when_tidying(False)  # chosen again in the Ongoing tab
    settings_dialog.show_choices("en", "system")
    assert tidying_combo.currentIndex() == 0


def test_the_montage_colors_are_set_here_and_follow_a_change_made_in_the_montage_tab(qtbot):
    settings_dialog = _build_dialog(qtbot)
    assert settings_dialog.character_colors_label.text() == "Character colors:"
    assert settings_dialog.sound_design_colors_label.text() == "Sound design colors:"

    assert list(settings_dialog.character_colors.swatches) == [
        "good_track",
        "bad_track",
        "improvisation_track",
        "character_folder",
    ]
    settings_dialog.sound_design_colors.swatches["sound_folder"].color_menu.color_chosen.emit("#0000ff")
    assert read_montage_colors().sound_folder == "#0000ff"

    save_montage_color("bad_track", "#ff0000")  # chosen in the Montage tab
    settings_dialog.show_choices("en", "system")
    assert settings_dialog.character_colors.swatches["bad_track"].toolTip() == "#ff0000"


def test_the_settings_have_the_general_shortcuts_highlight_edit_and_mix_reaper_finish_and_dictate_tabs(qtbot):
    window = _build_window(qtbot)

    settings_tabs = window.settings_dialog.settings_tabs

    assert [settings_tabs.tabText(index) for index in range(settings_tabs.count())] == [
        "General",
        "Shortcuts",
        "Highlight",
        "Edit and Mix",
        "Reaper",
        "Finish",
        "Dictate",
    ]


def test_the_places_choices_are_here_and_follow_a_change_made_in_before(qtbot):
    settings_dialog = _build_dialog(qtbot)
    places_choices = settings_dialog.places_choices
    assert places_choices.add_check_box.text() == "Add the places"

    save_places_layout(PlacesLayout.ONE_TRACK)  # chosen in Before, or asked by Generate
    settings_dialog.show_choices("en", "system")

    assert places_choices.layout_combo.currentData() == PlacesLayout.ONE_TRACK


def test_the_finish_tab_shows_the_grouping_choices_made_in_srt_analysis(qtbot):
    settings_dialog = _build_dialog(qtbot)
    save_is_grouping_quick_lines(False)

    settings_dialog.show_choices("en", "system")

    assert not settings_dialog.subtitle_grouping_choices.group_check_box.isChecked()


def test_the_arrows_jump_is_set_in_general_each_unit_keeping_its_value(qtbot):
    settings_dialog = _build_dialog(qtbot)
    unit_combo, value_spin_box = settings_dialog.jump_unit_combo, settings_dialog.jump_value_spin_box
    assert settings_dialog.settings_tabs.widget(GENERAL_TAB_INDEX).isAncestorOf(value_spin_box)
    assert (unit_combo.currentData(), value_spin_box.value(), value_spin_box.suffix()) == (JUMP_IN_SECONDS, 5.0, " s")
    value_spin_box.setValue(2.5)

    unit_combo.setCurrentIndex(unit_combo.findData(JUMP_IN_PERCENT))
    unit_combo.activated.emit(unit_combo.currentIndex())
    assert (value_spin_box.value(), value_spin_box.suffix()) == (5.0, " %")  # the percentage's own value
    value_spin_box.setValue(10)

    assert read_jump_unit() == JUMP_IN_PERCENT
    assert (read_jump_value(JUMP_IN_SECONDS), read_jump_value(JUMP_IN_PERCENT)) == (2.5, 10.0)
    next_dialog = _build_dialog(qtbot)  # read back by the next window
    assert (next_dialog.jump_unit_combo.currentData(), next_dialog.jump_value_spin_box.value()) == (JUMP_IN_PERCENT, 10)
