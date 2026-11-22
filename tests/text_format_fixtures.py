"""Fixtures of test_text_format.py, shared with the test files its tests moved to (not tests)."""

from easy_saga.core.episode.script.text_format import (
    TextFormat,
)

BOLD_RED = TextFormat(is_bold=True, text_color="#ff0000")
