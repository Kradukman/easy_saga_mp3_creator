"""A picture fitted to the width it is given, its proportions kept, its height capped."""

from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.scaled_image_label import APP_LOGO_PATH, ScaledImageLabel


def _build_panel(qtbot, width, height=1000, max_height_ratio=1 / 3):
    panel = QWidget()
    qtbot.addWidget(panel)
    image_label = ScaledImageLabel(APP_LOGO_PATH, max_height_ratio)
    panel_layout = QVBoxLayout(panel)
    panel_layout.setContentsMargins(0, 0, 0, 0)
    panel_layout.addWidget(image_label)
    panel_layout.addStretch()
    panel.resize(width, height)
    panel.show()
    qtbot.waitExposed(panel)
    return panel, image_label


def test_the_logo_is_packaged():
    assert APP_LOGO_PATH.is_file()


def _logo_height_per_width() -> float:
    logo_size = QImageReader(str(APP_LOGO_PATH)).size()  # read from the header: the picture is not decoded
    return logo_size.height() / logo_size.width()


def test_the_picture_fits_the_width_and_follows_a_resize(qtbot):
    panel, image_label = _build_panel(qtbot, 200, height=1500)
    shown_size = image_label.get_shown_size()
    assert shown_size.width() == 200 and abs(shown_size.height() - 200 * _logo_height_per_width()) <= 1  # kept
    assert abs(image_label.height() - shown_size.height()) <= 1  # no empty band (its height is rounded up)

    panel.resize(300, 1500)
    qtbot.waitUntil(lambda: image_label.get_shown_size().width() == 300)
    assert abs(image_label.get_shown_size().height() - 300 * _logo_height_per_width()) <= 1


def test_a_wide_panel_caps_the_height_and_the_width_follows(qtbot):
    panel_width = 600
    assert panel_width * _logo_height_per_width() > 200  # the picture would be taller than the cap
    _panel, image_label = _build_panel(qtbot, panel_width, height=600, max_height_ratio=1 / 3)
    shown_size = image_label.get_shown_size()
    assert shown_size.height() == 200
    assert abs(shown_size.width() - 200 / _logo_height_per_width()) <= 1  # narrower, centered
