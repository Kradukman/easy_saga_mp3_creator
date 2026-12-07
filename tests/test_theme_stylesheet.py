"""The app stylesheet from a theme: the focus outline's width without moving anything, the text enlarged only when the
theme asks for it."""

from dataclasses import replace

from easy_saga.ui.common.theme.theme_stylesheet import build_stylesheet
from easy_saga.ui.common.theme.theme_tokens import load_themes


def _studio_stylesheet(base_point_size: float = 13.0, **options) -> str:
    studio = replace(load_themes()["studio"], **options)
    return build_stylesheet(studio, studio.light, is_dark=False, base_point_size=base_point_size)


def test_a_plain_theme_keeps_a_one_pixel_focus_and_the_os_text_size(qapp):
    stylesheet = _studio_stylesheet()

    assert "border: 1px solid" in stylesheet and "padding: 5px 14px;" in stylesheet
    assert "font-size" not in stylesheet


def test_a_wider_focus_outline_is_taken_out_of_the_paddings(qapp):
    stylesheet = _studio_stylesheet(focus_width=3)

    assert "border: 3px solid" in stylesheet
    assert "padding: 3px 12px;" in stylesheet  # buttons: 5px 14px less the 2 extra pixels
    assert "padding: 1px 4px;" in stylesheet  # fields and tool buttons: 3px 6px
    assert "padding-right: 18px;" in stylesheet  # combo and spin boxes: 20px


def test_a_larger_text_scale_enlarges_the_interface_text_and_titles(qapp):
    stylesheet = _studio_stylesheet(base_point_size=12.0, text_scale=1.25)

    assert "font-size: 15.0pt;" in stylesheet
    assert 'QLabel[role="title"] { font-size: 18.8pt; }' in stylesheet
