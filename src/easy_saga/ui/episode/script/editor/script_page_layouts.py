"""Qt side of the page layouts: their translated names and the script font.

The layouts themselves are plain data in `core/episode/script/editing/page_layouts.py`.
"""

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QFont, QFontDatabase

from easy_saga.core.episode.script.editing.page_layouts import (
    BBC_RADIO_LAYOUT,
    ORIGINAL_FORMATTING_LAYOUT,
    US_PODCAST_LAYOUT,
    ScriptPageLayout,
)

DEFAULT_FONT_SIZE = 12
# Typewriter fonts used for scripts, first installed one wins.
_PREFERRED_SCRIPT_FONTS = ("Courier Prime", "Courier New", "Courier")


def get_layout_names() -> dict[str, str]:
    """Display name of each built-in layout, in the current language."""
    return {
        US_PODCAST_LAYOUT.key: QCoreApplication.translate("ScriptPageLayouts", "US podcast / audio drama"),
        BBC_RADIO_LAYOUT.key: QCoreApplication.translate("ScriptPageLayouts", "BBC radio drama"),
        ORIGINAL_FORMATTING_LAYOUT.key: QCoreApplication.translate("ScriptPageLayouts", "Original formatting"),
    }


def get_layout_display_name(page_layout: ScriptPageLayout) -> str:
    """Translated name of a built-in layout, or the name the user gave a custom one."""
    return get_layout_names().get(page_layout.key, page_layout.name)


def get_default_script_font() -> QFont:
    """The first installed typewriter font, else the system's fixed-width font, in 12 pt."""
    installed_families = set(QFontDatabase.families())
    for font_family in _PREFERRED_SCRIPT_FONTS:
        if font_family in installed_families:
            return QFont(font_family, DEFAULT_FONT_SIZE)
    fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    fixed_font.setPointSize(DEFAULT_FONT_SIZE)
    return fixed_font
