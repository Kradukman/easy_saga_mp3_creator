"""Formatting toolbar of the editor: bold, italic, underline, strikethrough, font, size, colors, clear.

It only says what the user chose (`text_format_chosen` with the one attribute changed); the Script
tab decides where the format goes (the letters, a character, a setup, a line type). It shows how
the letters at the cursor look (`show_format`).
"""

from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QComboBox, QFontComboBox, QHBoxLayout, QToolButton, QWidget

from easy_saga.ui.common.color_choice import ask_color
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon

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
        self.font_combo.activated.connect(lambda _index: self._emit(font_family=self.font_combo.currentFont().family()))
        self.size_combo = QComboBox(editable=True)
        self.size_combo.addItems([str(font_size) for font_size in _FONT_SIZES])
        self.size_combo.activated.connect(lambda _index: self._on_size_chosen())
        self.text_color_button = QToolButton(autoRaise=True)
        self.text_color_button.clicked.connect(self._choose_text_color)
        self.background_color_button = QToolButton(autoRaise=True)
        self.background_color_button.clicked.connect(self._choose_background_color)
        self.clear_button = QToolButton(autoRaise=True)
        self.clear_button.setText("⌫")
        self.clear_button.clicked.connect(self.clear_requested)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for toolbar_widget in (
            self.bold_button,
            self.italic_button,
            self.underline_button,
            self.strikethrough_button,
            self.font_combo,
            self.size_combo,
            self.text_color_button,
            self.background_color_button,
            self.clear_button,
        ):
            layout.addWidget(toolbar_widget)
        self._update_color_buttons()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_format(self, shown_format: TextFormat, display_font: QFont | None = None) -> None:
        """How the letters at the cursor look (nothing is emitted); `display_font` where no font or size was chosen."""
        if display_font is not None:
            shown_format = replace(
                shown_format,
                font_family=shown_format.font_family or display_font.family(),
                font_size=shown_format.font_size or display_font.pointSizeF(),
            )
        for style_button, attribute_name in self._list_style_buttons():
            style_button.blockSignals(True)
            style_button.setChecked(bool(getattr(shown_format, attribute_name)))
            style_button.blockSignals(False)
        if shown_format.font_family:
            self.font_combo.blockSignals(True)
            self.font_combo.setCurrentFont(QFont(shown_format.font_family))
            self.font_combo.blockSignals(False)
        if shown_format.font_size > 0:
            self.size_combo.setEditText(f"{shown_format.font_size:g}")

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.bold_button.setToolTip(self.tr("Bold"))
        self.italic_button.setToolTip(self.tr("Italic"))
        self.underline_button.setToolTip(self.tr("Underline"))
        self.strikethrough_button.setToolTip(self.tr("Strikethrough"))
        self.font_combo.setToolTip(self.tr("Font of the selected letters"))
        self.size_combo.setToolTip(self.tr("Size of the selected letters"))
        self.text_color_button.setToolTip(self.tr("Text color"))
        self.background_color_button.setToolTip(self.tr("Background color"))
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

    def _choose_text_color(self) -> None:
        """The color dialog opens on the last color chosen."""
        chosen_color = ask_color(self, self._text_color, self.tr("Text color"))
        if chosen_color is not None:
            self._text_color = chosen_color
            self._update_color_buttons()
            self._emit(text_color=self._text_color)

    def _choose_background_color(self) -> None:
        chosen_color = ask_color(self, self._background_color, self.tr("Background color"))
        if chosen_color is not None:
            self._background_color = chosen_color
            self._update_color_buttons()
            self._emit(background_color=self._background_color)

    def _update_color_buttons(self) -> None:
        self.text_color_button.setIcon(build_color_swatch_icon(self._text_color))
        self.background_color_button.setIcon(build_color_swatch_icon(self._background_color))

    def _emit(self, **attribute_values: object) -> None:
        self.text_format_chosen.emit(TextFormat(**attribute_values))
