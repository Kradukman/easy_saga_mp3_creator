"""Row of buttons above the script: choose the full script or a list per element type.

The buttons are colored like the text, so the row is also the color legend.
A ☰ button on the left shows or hides the chapter panel; ✎ turns the script into the editor.
"""

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QToolButton, QWidget

from easy_saga.core.script_analysis.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.script_highlighter import get_element_type_color, is_dark_palette

# View keys: the full script, one per element type, and the doubtful segments.
SCRIPT_VIEW = "script"
TO_CHECK_VIEW = "to_check"
_ELEMENT_TYPE_VIEWS = (
    ScriptElementType.CHAPTER,
    ScriptElementType.CHARACTER,
    ScriptElementType.DIALOG,
    ScriptElementType.INDICATION,
    ScriptElementType.SOUND_DESIGN,
    ScriptElementType.MUSIC,
    ScriptElementType.NOTE,
)
VIEW_KEYS = (SCRIPT_VIEW, *(element_type.value for element_type in _ELEMENT_TYPE_VIEWS), TO_CHECK_VIEW)
# Same amber as the dotted underline of doubtful segments in the text.
_TO_CHECK_COLOR = "#e0a000"


class ScriptViewSelector(QWidget):
    """Exclusive view buttons with counts, plus the chapter panel toggle."""

    view_selected = Signal(str)  # one of VIEW_KEYS
    chapter_panel_toggled = Signal(bool)  # True when the panel must be shown
    edit_mode_toggled = Signal(bool)  # True: the script view becomes the editor

    def __init__(self) -> None:
        super().__init__()
        self._counts_by_view: dict[str, int] = {}
        self.chapter_panel_button = QToolButton(checkable=True, checked=True)
        self.chapter_panel_button.setText("☰")
        self.chapter_panel_button.toggled.connect(self.chapter_panel_toggled)
        self.edit_button = QToolButton(checkable=True, checked=True)  # the editor is the default view
        self.edit_button.toggled.connect(self.edit_mode_toggled)
        self._view_button_group = QButtonGroup(self)
        self.view_buttons = {view_key: QToolButton(checkable=True) for view_key in VIEW_KEYS}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.chapter_panel_button)
        layout.addWidget(self.edit_button)
        for view_key, view_button in self.view_buttons.items():
            self._view_button_group.addButton(view_button)
            view_button.clicked.connect(lambda _checked, key=view_key: self.view_selected.emit(key))
            layout.addWidget(view_button)
        layout.addStretch()
        self.view_buttons[SCRIPT_VIEW].setChecked(True)
        self._update_colors()
        self.retranslate()

    def set_counts(self, counts_by_view: dict[str, int]) -> None:
        """Show how many items each view has; views with nothing are disabled."""
        self._counts_by_view = counts_by_view
        for view_key, view_button in self.view_buttons.items():
            view_button.setEnabled(view_key == SCRIPT_VIEW or counts_by_view.get(view_key, 0) > 0)
        self.retranslate()

    def select_view(self, view_key: str) -> None:
        """Check the button of a view (without emitting view_selected)."""
        self.view_buttons[view_key].setChecked(True)

    def set_edit_mode(self, is_editing: bool) -> None:
        """Reflect the edit mode on the ✎ button (without emitting edit_mode_toggled)."""
        self.edit_button.blockSignals(True)
        self.edit_button.setChecked(is_editing)
        self.edit_button.blockSignals(False)

    def set_chapter_panel_shown(self, is_shown: bool) -> None:
        """Reflect the chapter panel visibility on the ☰ button."""
        self.chapter_panel_button.setChecked(is_shown)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        elif event.type() == QEvent.Type.PaletteChange:
            self._update_colors()
        super().changeEvent(event)

    def retranslate(self) -> None:
        """Button texts in the current language, with their counts."""
        view_names = {
            SCRIPT_VIEW: self.tr("Script"),
            ScriptElementType.CHAPTER.value: self.tr("Chapters"),
            ScriptElementType.CHARACTER.value: self.tr("Characters"),
            ScriptElementType.DIALOG.value: self.tr("Dialog"),
            ScriptElementType.INDICATION.value: self.tr("Indications"),
            ScriptElementType.SOUND_DESIGN.value: self.tr("Sound design"),
            ScriptElementType.MUSIC.value: self.tr("Music"),
            ScriptElementType.NOTE.value: self.tr("Notes"),
            TO_CHECK_VIEW: self.tr("To check"),
        }
        for view_key, view_button in self.view_buttons.items():
            view_count = self._counts_by_view.get(view_key)
            view_button.setText(view_names[view_key] if view_count is None else f"{view_names[view_key]} ({view_count})")
        self.chapter_panel_button.setToolTip(self.tr("Show or hide the chapters"))
        self.edit_button.setText(self.tr("✎ Edit"))
        self.edit_button.setToolTip(
            self.tr("Edit the script: Return goes from character to dialog and back, Tab changes the line type")
        )

    def _update_colors(self) -> None:
        """Color each button like its element type in the text (legend role)."""
        is_dark = is_dark_palette(self.palette())
        for element_type in _ELEMENT_TYPE_VIEWS:
            color = get_element_type_color(element_type, is_dark)
            style_sheet = f"QToolButton:enabled {{ color: {color.name()}; }}" if color is not None else ""
            self.view_buttons[element_type.value].setStyleSheet(style_sheet)
        self.view_buttons[TO_CHECK_VIEW].setStyleSheet(f"QToolButton:enabled {{ color: {_TO_CHECK_COLOR}; }}")
