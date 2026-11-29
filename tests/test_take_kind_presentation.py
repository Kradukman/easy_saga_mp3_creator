"""Each kind of take has its color, shown as a dot before its name."""

import pytest
from PySide6.QtGui import QColor

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.episode.rushes.take_kind_presentation import TAKE_KIND_COLORS, get_take_kind_icon


@pytest.mark.parametrize(
    ("take_kind", "color_name"),
    [
        (TakeKind.GOOD, "#2e9e44"),  # green
        (TakeKind.BAD, "#d64541"),  # red
        (TakeKind.IMPROVISATION, "#f08c00"),  # orange
        (TakeKind.BLOOPER, "#f2c200"),  # yellow
        (TakeKind.NOT_A_TAKE, "#000000"),  # black
        (TakeKind.OUTTAKE, "#9aa0a6"),  # grey
    ],
)
def test_each_kind_is_a_dot_of_its_color(qapp, take_kind, color_name):
    assert TAKE_KIND_COLORS[take_kind] == color_name
    dot_image = get_take_kind_icon(take_kind).pixmap(12, 12).toImage()
    center = dot_image.pixelColor(dot_image.width() // 2, dot_image.height() // 2)
    assert center.name() == QColor(color_name).name()


def test_every_kind_has_a_color_and_no_kind_no_dot(qapp):
    assert set(TAKE_KIND_COLORS) == set(TakeKind)
    assert get_take_kind_icon(None).isNull()
