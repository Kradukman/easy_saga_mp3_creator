"""Formatting toolbar of the editor: bold, italic, underline, strikethrough, font, size, colors, clear.

It only says what the user chose (`text_format_chosen` with the one attribute changed); the Script
tab decides where the format goes (the letters, a character, a setup, a line type). It shows how
the letters at the cursor look (`show_format`).
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QComboBox, QFontComboBox, QToolButton, QWidget

from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.common.accessible_names import name_icon_button
from easy_saga.ui.common.color_choice import ColorMenu
from easy_saga.ui.common.flow_layout import FlowLayout, build_control_group, compact_font_combo
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing

_FONT_SIZES = (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72)
_DEFAULT_TEXT_COLOR = "#000000"
_DEFAULT_BACKGROUND_COLOR = "#ffff00"


class TextFormatToolbar(QWidget):
    """B I U S, font, size, text color, background color, clear formatting."""

    text_format_chosen = Signal(object)  # TextFormat with only the chosen attribute set
    clear_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._text_color = _DEFAULT_TEXT_COLOR
        self._background_color = _DEFAULT_BACKGROUND_COLOR
        self.bold_button = self._build_style_button("B", "is_bold")
        self.italic_button = self._build_style_button("I", "is_italic")
        self.underline_button = self._build_style_button("U", "is_underlined")
        self.strikethrough_button = self._build_style_button("S", "is_strikethrough")
        self._style_buttons_font()
        self.font_combo = QFontComboBox()
        compact_font_combo(self.font_combo)
        self.font_combo.activated.connect(lambda _index: self._emit(font_family=self.font_combo.currentFont().family()))
        self.size_combo = QComboBox(editable=True)
        self.size_combo.addItems([str(font_size) for font_size in _FONT_SIZES])
        self.size_combo.activated.connect(lambda _index: self._on_size_chosen())
        # Like word processors: a click gives the button's color, its arrow opens the palette.
        self.text_color_button, self.text_color_menu = self._build_color_button(self._on_text_color_chosen)
        self.background_color_button, self.background_color_menu = self._build_color_button(
            self._on_background_color_chosen
        )
        self.text_color_button.clicked.connect(lambda: self._emit(text_color=self._text_color))
        self.background_color_button.clicked.connect(lambda: self._emit(background_color=self._background_color))
        self.clear_button = QToolButton(autoRaise=True)
        self.clear_button.setText("⌫")
        self.clear_button.clicked.connect(self.clear_requested)
        # Groups that wrap to another line when the area is narrow (never a minimum width).
        self._groups_layout = FlowLayout(self, spacing.SPACING_M, spacing.SPACING_XS)
        self._groups_layout.setContentsMargins(0, 0, 0, 0)
        for group_widgets in (
            (self.bold_button, self.italic_button, self.underline_button, self.strikethrough_button),
            (self.font_combo, self.size_combo),
            (self.text_color_button, self.background_color_button, self.clear_button),
        ):
            self._groups_layout.addWidget(build_control_group(*group_widgets))
        self._update_color_buttons()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def add_leading_group(self, group: QWidget) -> None:
        """A group before the formatting buttons (the Script tab's "Apply to"), wrapping with them."""
        self._groups_layout.insertWidget(0, group)

    def show_format(self, shown_format: TextFormat, display_font: QFont | None = None) -> None:
        """How the letters at the cursor look (nothing is emitted); `display_font` where no font or size was chosen."""
        if display_font is not None:
            shown_format = replace(
                shown_format,
                font_family=shown_format.font_family or display_font.family(),
                font_size=shown_format.font_size or display_font.pointSizeF(),
            )
        for style_button, attribute_name in self._list_style_buttons():
            with QSignalBlocker(style_button):
                style_button.setChecked(bool(getattr(shown_format, attribute_name)))
        if shown_format.font_family:
            with QSignalBlocker(self.font_combo):
                self.font_combo.setCurrentFont(QFont(shown_format.font_family))
        if shown_format.font_size > 0:
            self.size_combo.setEditText(f"{shown_format.font_size:g}")

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.bold_button.setToolTip(self.tr("Bold"))
        self.italic_button.setToolTip(self.tr("Italic"))
        self.underline_button.setToolTip(self.tr("Underline"))
        self.strikethrough_button.setToolTip(self.tr("Strikethrough"))
        self.font_combo.setToolTip(self.tr("Font of the selected letters"))
        self.font_combo.setAccessibleName(self.tr("Font"))
        self.size_combo.setToolTip(self.tr("Size of the selected letters"))
        self.size_combo.setAccessibleName(self.tr("Size"))
        name_icon_button(self.text_color_button, self.tr("Text color (the arrow: other colors)"))
        name_icon_button(self.background_color_button, self.tr("Background color (the arrow: other colors)"))
        self.text_color_menu.dialog_title = self.tr("Text color")
        self.background_color_menu.dialog_title = self.tr("Background color")
        self.clear_button.setToolTip(self.tr("Clear the formatting of the selected letters"))

    # ----- Private ------------------------------------------------------------

    def _build_style_button(self, text: str, attribute_name: str) -> QToolButton:
        style_button = QToolButton(checkable=True, autoRaise=True)
        style_button.setText(text)
        style_button.clicked.connect(lambda is_checked: self._emit(**{attribute_name: is_checked}))
        return style_button

    def _style_buttons_font(self) -> None:
        """B in bold, I in italic, U underlined, S struck out: the buttons show what they do."""
        for style_button, attribute_name in self._list_style_buttons():
            button_font = style_button.font()
            button_font.setBold(attribute_name == "is_bold")
            button_font.setItalic(attribute_name == "is_italic")
            button_font.setUnderline(attribute_name == "is_underlined")
            button_font.setStrikeOut(attribute_name == "is_strikethrough")
            style_button.setFont(button_font)

    def _list_style_buttons(self) -> list[tuple[QToolButton, str]]:
        return [
            (self.bold_button, "is_bold"),
            (self.italic_button, "is_italic"),
            (self.underline_button, "is_underlined"),
            (self.strikethrough_button, "is_strikethrough"),
        ]

    def _on_size_chosen(self) -> None:
        try:
            font_size = float(self.size_combo.currentText().replace(",", "."))
        except ValueError:
            return
        if font_size > 0:
            self._emit(font_size=font_size)

    def _build_color_button(self, on_color_chosen: Callable[[str], None]) -> tuple[QToolButton, ColorMenu]:
        color_button = QToolButton(autoRaise=True)
        color_menu = ColorMenu(self)
        color_menu.color_chosen.connect(on_color_chosen)
        color_button.setMenu(color_menu)
        color_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        return color_button, color_menu

    def _on_text_color_chosen(self, chosen_color: str) -> None:
        """A color of the palette: it becomes the button's color and is applied."""
        self._text_color = chosen_color
        self._update_color_buttons()
        self._emit(text_color=self._text_color)

    def _on_background_color_chosen(self, chosen_color: str) -> None:
        self._background_color = chosen_color
        self._update_color_buttons()
        self._emit(background_color=self._background_color)

    def _update_color_buttons(self) -> None:
        self.text_color_menu.current_color = self._text_color  # the system dialog opens on the button's color
        self.background_color_menu.current_color = self._background_color
        self.text_color_button.setIcon(build_color_swatch_icon(self._text_color))
        self.background_color_button.setIcon(build_color_swatch_icon(self._background_color))

    def _emit(self, **attribute_values: object) -> None:
        self.text_format_chosen.emit(TextFormat(**attribute_values))
