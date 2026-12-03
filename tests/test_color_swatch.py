"""A color swatch: shows the color it reads, saves the color chosen in its menu and says so."""

from easy_saga.ui.common.color_swatch import ColorSwatch


def test_a_chosen_color_is_saved_shown_and_announced(qtbot):
    saved_colors = ["#112233"]
    swatch = ColorSwatch(lambda: saved_colors[-1], saved_colors.append)
    qtbot.addWidget(swatch)
    assert swatch.toolTip() == "#112233"

    with qtbot.waitSignal(swatch.color_changed):
        swatch.color_menu.color_chosen.emit("#445566")

    assert saved_colors == ["#112233", "#445566"]
    assert swatch.toolTip() == "#445566"
    assert swatch.color_menu.current_color == "#445566"
