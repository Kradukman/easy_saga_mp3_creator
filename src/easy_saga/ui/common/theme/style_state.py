"""How a widget asks for a look without its own stylesheet: dynamic properties the app stylesheet styles.

`set_style_state(widget, "dropTarget", True)` for a state that changes; `set_text_role(label, "title")` for
a kind of text; `set_text_color(widget, color)` only for content colors (a line type's legend color).
"""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialogButtonBox, QFrame, QWidget

_TITLE_FONT_SCALE = 1.25
TEXT_ROLES = ("title", "section", "muted", "danger")


def set_style_state(widget: QWidget, state_name: str, is_on: bool) -> None:
    """Turn a styled state on or off (e.g. "dropTarget"); Qt only re-reads the stylesheet after a repolish."""
    if bool(widget.property(state_name)) == is_on:
        return
    widget.setProperty(state_name, is_on)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_style_role(widget: QWidget, role: str) -> None:
    """A kind of widget the stylesheet knows: "primary" button, "toolbar", "bar" or "card" frame, "separator"."""
    widget.setProperty("role", role)


def set_primary_buttons(button_box: QDialogButtonBox) -> None:
    """The dialog's main action (OK, Save…: the accept role) in the accent color; Cancel and Close stay neutral."""
    for button in button_box.buttons():
        if button_box.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole:
            set_style_role(button, "primary")


def set_text_role(widget: QWidget, role: str) -> None:
    """A kind of text: "title" (larger, bold), "section" (bold header), "muted" (secondary),
    "danger" (a problem found, in red; also for a flat button)."""
    widget.setProperty("role", role)
    if role == "title":
        title_font = widget.font()
        title_font.setPointSizeF(title_font.pointSizeF() * _TITLE_FONT_SCALE)
        widget.setFont(title_font)


def set_text_color(widget: QWidget, color: QColor | None) -> None:
    """Color the text of an enabled widget with a content color (None: the theme's text color)."""
    widget.setStyleSheet(f"*:enabled {{ color: {color.name()}; }}" if color is not None else "")


def build_separator() -> QFrame:
    """A thin vertical line between groups of a toolbar."""
    separator = QFrame()
    separator.setFrameShape(QFrame.Shape.VLine)
    set_style_role(separator, "separator")
    return separator
