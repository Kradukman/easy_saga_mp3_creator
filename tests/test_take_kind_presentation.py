"""Each kind of take has its color, shown as a dot before its name."""

import pytest
from PySide6.QtGui import QColor

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
from easy_saga.ui.common.take_colors import TakeColorFeature, save_are_take_colors_shared, save_take_color
from easy_saga.ui.common.take_kind_presentation import format_dialog_label, get_take_kind_icon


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
    assert DEFAULT_TAKE_KIND_COLORS[take_kind] == color_name
    assert _read_dot_color(take_kind) == QColor(color_name).name()


def test_every_kind_has_a_color_and_no_kind_no_dot(qapp):
    assert set(DEFAULT_TAKE_KIND_COLORS) == set(TakeKind)
    assert get_take_kind_icon(None).isNull()


def test_the_dot_follows_the_rushes_take_color(qapp):
    save_take_color(TakeKind.BAD, "#123456")  # shared: every feature's
    assert _read_dot_color(TakeKind.BAD) == "#123456"

    save_are_take_colors_shared(False)
    save_take_color(TakeKind.BAD, "#654321", TakeColorFeature.RUSHES)
    assert _read_dot_color(TakeKind.BAD) == "#654321"


def _read_dot_color(take_kind):
    dot_image = get_take_kind_icon(take_kind).pixmap(12, 12).toImage()
    return dot_image.pixelColor(dot_image.width() // 2, dot_image.height() // 2).name()


def test_a_take_of_a_part_shows_the_words_of_its_part(qapp):
    dialog_line = DialogLine(2, "JOE", "", "Hello Frank. I'm so happy to be here!")

    assert format_dialog_label(dialog_line) == "JOE: Hello Frank. I'm so happy to be here!"
    assert format_dialog_label(dialog_line, (2, 8)) == "JOE (part): I'm so happy to be here!"
