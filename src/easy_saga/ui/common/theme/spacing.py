"""The spacing scale (a 4 px grid) and the margins of pages, dialogs and toolbars (see expert-ui-designer)."""

from PySide6.QtWidgets import QFormLayout, QLayout

SPACING_XS = 4
SPACING_S = 8
SPACING_M = 12
SPACING_L = 16
SPACING_XL = 24


def apply_page_margins(layout: QLayout) -> None:
    """A page or a panel of the main window: room around the content, a regular gap between blocks."""
    layout.setContentsMargins(SPACING_L, SPACING_M, SPACING_L, SPACING_M)
    layout.setSpacing(SPACING_S)


def apply_dialog_margins(layout: QLayout) -> None:
    """A dialog window: wider margins, more air between blocks."""
    layout.setContentsMargins(SPACING_L, SPACING_L, SPACING_L, SPACING_L)
    layout.setSpacing(SPACING_M)


def apply_toolbar_margins(layout: QLayout) -> None:
    """A toolbar row: tight vertically, a gap between its controls."""
    layout.setContentsMargins(SPACING_S, SPACING_XS + 2, SPACING_S, SPACING_XS + 2)
    layout.setSpacing(SPACING_S)


def apply_form_spacing(form_layout: QFormLayout) -> None:
    """Label / field rows: room between rows and between a label and its field."""
    form_layout.setHorizontalSpacing(SPACING_M)
    form_layout.setVerticalSpacing(SPACING_S)
