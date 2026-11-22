"""Tests for the light / dark theme switch.

The headless "offscreen" Qt platform used by the tests ignores color scheme
requests, so we record the requested scheme instead of reading it back from Qt.
"""

import pytest
from PySide6.QtCore import Qt

from easy_saga.ui.common.color_theme import apply_color_theme


@pytest.mark.parametrize(
    ("theme_code", "expected_color_scheme"),
    [
        ("dark", Qt.ColorScheme.Dark),
        ("light", Qt.ColorScheme.Light),
        ("system", Qt.ColorScheme.Unknown),
        ("not-a-theme", Qt.ColorScheme.Unknown),
    ],
)
def test_apply_color_theme_requests_qt_color_scheme(recording_style_hints, theme_code, expected_color_scheme):
    apply_color_theme(theme_code)

    assert recording_style_hints.requested_color_scheme == expected_color_scheme
