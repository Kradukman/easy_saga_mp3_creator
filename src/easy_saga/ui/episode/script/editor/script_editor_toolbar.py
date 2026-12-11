"""Toolbar of the script editor: type of the current line, page layout, font and size.

The layout is chosen per episode (saved in the project): a built-in layout, one of the
user's own layouts, or the original formatting of the imported file. The layout list
also creates and edits the user's layouts. The font is remembered between sessions (QSettings).
"""

from PySide6.QtCore import QSettings, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QComboBox, QFontComboBox, QLabel, QSpinBox, QWidget

from easy_saga.ui.common.flow_layout import compact_font_combo
from easy_saga.ui.common.flow_layout import FlowLayout, build_control_group
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.line_types import list_editable_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.episode.script.line_type_presentation import build_type_icon, get_type_name
from easy_saga.core.episode.script.editing.page_layouts import (
    BBC_RADIO_LAYOUT,
    DEFAULT_LAYOUT_KEY,
    ORIGINAL_FORMATTING_LAYOUT,
    US_PODCAST_LAYOUT,
    ScriptPageLayout,
    find_page_layout,
)
from easy_saga.ui.episode.script.editor.script_page_layouts import get_default_script_font, get_layout_display_name

FONT_FAMILY_SETTING = "editor/font_family"
FONT_SIZE_SETTING = "editor/font_size"
_MIN_FONT_SIZE = 6
_MAX_FONT_SIZE = 36
# Items of the layout list that are commands, not layouts.
_NEW_LAYOUT_ITEM = "__new_layout__"
_EDIT_LAYOUT_ITEM = "__edit_layout__"
_SAVE_LAYOUT_ITEM = "__save_layout__"
_SAVE_AS_NEW_LAYOUT_ITEM = "__save_as_new_layout__"
_RESET_CHANGES_ITEM = "__reset_layout_changes__"
_BUILT_IN_LAYOUTS = (US_PODCAST_LAYOUT, BBC_RADIO_LAYOUT)


class ScriptEditorToolbar(QWidget):
    """Type combo (shows and changes the current line type), layout combo, font list and size."""

    element_type_chosen = Signal(object)  # ScriptElementType
    page_layout_changed = Signal(object)  # ScriptPageLayout
    # (layout, is_new): edit this user's layout, or make a new one starting from this layout.
    layout_editing_requested = Signal(object, bool)
    layout_save_requested = Signal(bool)  # save the episode's formatting in a layout; True: as a new layout
    layout_changes_reset_requested = Signal()  # give up the episode's changes to the layout
    script_font_changed = Signal(QFont)

    def __init__(self) -> None:
        super().__init__()
        self.type_label, self.layout_label, self.font_label = QLabel(), QLabel(), QLabel()
        self.type_combo = QComboBox()
        self.type_combo.activated.connect(self._on_type_activated)
        self.layout_combo = QComboBox()
        self.layout_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)  # "(modified)" shows whole
        self.font_combo = QFontComboBox()
        compact_font_combo(self.font_combo)
        self.font_size_spin_box = QSpinBox(minimum=_MIN_FONT_SIZE, maximum=_MAX_FONT_SIZE)
        self._custom_layouts: tuple[ScriptPageLayout, ...] = ()
        self._page_layout_key = DEFAULT_LAYOUT_KEY
        self._is_layout_modified = False  # the episode changed the layout's styles (not saved as a custom layout)
        self._restore_saved_choices()
        self.layout_combo.activated.connect(self._on_layout_activated)
        self.font_combo.currentFontChanged.connect(self._on_font_chosen)
        self.font_size_spin_box.valueChanged.connect(self._on_font_chosen)
        # Label + field groups that wrap to another line when the area is narrow (never a minimum width).
        toolbar_layout = FlowLayout(self, spacing.SPACING_L, spacing.SPACING_XS)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        self.type_group = build_control_group(self.type_label, self.type_combo)
        toolbar_layout.addWidget(self.type_group)
        toolbar_layout.addWidget(build_control_group(self.layout_label, self.layout_combo))
        toolbar_layout.addWidget(build_control_group(self.font_label, self.font_combo, self.font_size_spin_box))
        for group_label in (self.type_label, self.layout_label, self.font_label):
            style_state.set_text_role(group_label, "muted")
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self.retranslate)

    def get_page_layout(self) -> ScriptPageLayout:
        """The page layout chosen."""
        return find_page_layout(self._page_layout_key, self._custom_layouts)

    def set_type_choice_shown(self, is_shown: bool) -> None:
        """The read view hides the line type; the layout and font stay."""
        self.type_group.setVisible(is_shown)

    def set_custom_layouts(self, custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own layouts of the project (the chosen layout stays chosen if it still exists)."""
        self._custom_layouts = custom_layouts
        self._fill_layout_combo()

    def select_page_layout(self, layout_key: str) -> None:
        """Show this layout as chosen (without emitting page_layout_changed)."""
        self._page_layout_key = layout_key
        self._fill_layout_combo()

    def set_layout_modified(self, is_modified: bool) -> None:
        """Show "(modified)" on the layout, and the commands to save or give up the episode's changes."""
        if is_modified != self._is_layout_modified:
            self._is_layout_modified = is_modified
            self._fill_layout_combo()
            self.layout_combo.updateGeometry()  # the longer name gets its width in the row
            self.updateGeometry()

    def get_script_font(self) -> QFont:
        """The font chosen, at the size chosen."""
        script_font = QFont(self.font_combo.currentFont())
        script_font.setPointSize(self.font_size_spin_box.value())
        return script_font

    def show_current_type(self, element_type: ScriptElementType) -> None:
        """Reflect the type at the cursor (without emitting element_type_chosen)."""
        self.type_combo.setCurrentIndex(self.type_combo.findData(element_type.value))

    def retranslate(self) -> None:
        self.type_label.setText(self.tr("Type:"))
        self.layout_label.setText(self.tr("Layout:"))
        self.font_label.setText(self.tr("Display font:"))
        self.font_size_spin_box.setAccessibleName(self.tr("Display font size"))
        self.type_combo.setToolTip(self.tr("Tab / Shift+Tab also change the type"))
        self._fill_type_combo()
        self._fill_layout_combo()

    def _fill_type_combo(self) -> None:
        current_type_value = self.type_combo.currentData()
        is_dark = is_dark_palette(self.palette())
        self.type_combo.clear()
        for element_type in list_editable_types():
            self.type_combo.addItem(
                build_type_icon(element_type, is_dark), get_type_name(element_type), element_type.value
            )
        if current_type_value:
            self.type_combo.setCurrentIndex(self.type_combo.findData(current_type_value))

    def _fill_layout_combo(self) -> None:
        """Built-in layouts, the user's layouts, the original formatting, then the New / Edit commands."""
        self.layout_combo.clear()
        for page_layout in (*_BUILT_IN_LAYOUTS, *self._custom_layouts, ORIGINAL_FORMATTING_LAYOUT):
            layout_name = get_layout_display_name(page_layout)
            if self._is_layout_modified and page_layout.key == self._page_layout_key:
                layout_name = self.tr("{0} (modified)").format(layout_name)
            self.layout_combo.addItem(layout_name, page_layout.key)
        self.layout_combo.insertSeparator(self.layout_combo.count())
        if not self.get_page_layout().uses_source_formatting:
            self.layout_combo.addItem(self.tr("Save layout"), _SAVE_LAYOUT_ITEM)
            self.layout_combo.addItem(self.tr("Save as a new layout…"), _SAVE_AS_NEW_LAYOUT_ITEM)
        if self._is_layout_modified:
            self.layout_combo.addItem(self.tr("Give up the changes"), _RESET_CHANGES_ITEM)
        self.layout_combo.addItem(self.tr("New layout…"), _NEW_LAYOUT_ITEM)
        if self.get_page_layout() in self._custom_layouts:
            self.layout_combo.addItem(self.tr("Edit this layout…"), _EDIT_LAYOUT_ITEM)
        self.layout_combo.setCurrentIndex(max(self.layout_combo.findData(self.get_page_layout().key), 0))
        self.layout_combo.setToolTip(
            self.tr("Original formatting: the script as in the imported file (Ctrl+B / I / U to format)")
            if self.get_page_layout().uses_source_formatting
            else self.tr("Page layout: how each line type looks. Your own layouts are created and saved here too.")
        )

    def _restore_saved_choices(self) -> None:
        self._fill_layout_combo()
        default_font = get_default_script_font()
        self.font_combo.setCurrentFont(QFont(QSettings().value(FONT_FAMILY_SETTING, default_font.family())))
        self.font_size_spin_box.setValue(int(QSettings().value(FONT_SIZE_SETTING, default_font.pointSize())))

    def _on_type_activated(self, type_index: int) -> None:
        self.element_type_chosen.emit(ScriptElementType(self.type_combo.itemData(type_index)))

    def _on_layout_activated(self, layout_index: int) -> None:
        """A layout was chosen, or New / Edit layout (then the current layout stays shown as chosen)."""
        chosen_item = self.layout_combo.itemData(layout_index)
        if chosen_item in (_SAVE_LAYOUT_ITEM, _SAVE_AS_NEW_LAYOUT_ITEM, _RESET_CHANGES_ITEM):
            self.layout_combo.setCurrentIndex(self.layout_combo.findData(self._page_layout_key))
            if chosen_item == _RESET_CHANGES_ITEM:
                self.layout_changes_reset_requested.emit()
            else:
                self.layout_save_requested.emit(chosen_item == _SAVE_AS_NEW_LAYOUT_ITEM)
            return
        if chosen_item in (_NEW_LAYOUT_ITEM, _EDIT_LAYOUT_ITEM):
            self.layout_combo.setCurrentIndex(self.layout_combo.findData(self._page_layout_key))
            self.layout_editing_requested.emit(self.get_page_layout(), chosen_item == _NEW_LAYOUT_ITEM)
            return
        self._page_layout_key = chosen_item
        self._fill_layout_combo()  # shows "Edit this layout…" for a user's layout
        self.page_layout_changed.emit(self.get_page_layout())

    def _on_font_chosen(self, *_changed_value: object) -> None:
        script_font = self.get_script_font()
        QSettings().setValue(FONT_FAMILY_SETTING, script_font.family())
        QSettings().setValue(FONT_SIZE_SETTING, script_font.pointSize())
        self.script_font_changed.emit(script_font)
