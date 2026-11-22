"""Tests for the formatting toolbar's color buttons: a click gives the button's color, the arrow a palette."""

from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar


def _build_toolbar(qtbot) -> TextFormatToolbar:
    toolbar = TextFormatToolbar()
    qtbot.addWidget(toolbar)
    return toolbar


def test_a_palette_color_is_applied_and_becomes_the_buttons_color(qtbot):
    toolbar = _build_toolbar(qtbot)

    with qtbot.waitSignal(toolbar.text_format_chosen) as palette_signal:
        toolbar.text_color_menu.swatch_buttons["#c00000"].click()
    assert palette_signal.args == [TextFormat(text_color="#c00000")]

    with qtbot.waitSignal(toolbar.text_format_chosen) as button_signal:
        toolbar.text_color_button.click()  # no dialog: the last color again
    assert button_signal.args == [TextFormat(text_color="#c00000")]


def test_the_background_button_gives_its_color_at_once(qtbot):
    toolbar = _build_toolbar(qtbot)

    with qtbot.waitSignal(toolbar.text_format_chosen) as button_signal:
        toolbar.background_color_button.click()

    assert button_signal.args == [TextFormat(background_color="#ffff00")]


def test_the_toolbar_emits_one_attribute_and_shows_the_format(qtbot):
    toolbar = TextFormatToolbar()
    qtbot.addWidget(toolbar)

    with qtbot.waitSignal(toolbar.text_format_chosen) as format_signal:
        toolbar.italic_button.click()
    assert format_signal.args == [TextFormat(is_italic=True)]

    toolbar.show_format(TextFormat(is_bold=True, is_italic=False))
    assert toolbar.bold_button.isChecked() and not toolbar.italic_button.isChecked()
