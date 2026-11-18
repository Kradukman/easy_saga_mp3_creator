"""Dialog to create or edit one of the user's own page layouts, with a live preview.

One row per kind of line: indents, space above, capitals, bold, italic, underline and
the tag shown in the margin. The preview is a script editor showing a short sample script
in the layout being edited; it can be formatted directly (WYSIWYG): click a line of the sample,
choose a format in the toolbar, and every line of that type takes it.
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import InlineSegment, ScriptElement
from easy_saga.core.episode.script.editing.page_layouts import LAID_OUT_TYPES, ElementPageFormat, ScriptPageLayout
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.line_type_presentation import get_type_name
from easy_saga.ui.episode.script.editor.editor_block_properties import read_line_state
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar

_MAX_INDENT_INCHES = 5.0
_MAX_SPACE_LINES = 4.0
_MAX_TEXT_WIDTH_INCHES = 10.0
_MIN_TEXT_WIDTH_INCHES = 3.0
# ElementPageFormat check box fields, in column order.
_FLAG_FIELD_NAMES = ("is_all_caps", "is_bold", "is_italic", "is_underlined")
_SPEECH_DIRECTION_ROW_KEY = "speech_direction"
_PREVIEW_ELEMENTS = [
    ScriptElement(ScriptElementType.SCENE, "Scène 1 - Le hangar"),
    ScriptElement(ScriptElementType.SOUND_DESIGN, "Explosions en fond"),
    ScriptElement(ScriptElementType.MUSIC, "Thème de l'évasion"),
    ScriptElement(ScriptElementType.CHARACTER, "Neli"),
    ScriptElement(ScriptElementType.INDICATION, "essoufflée", is_in_speech=True),
    ScriptElement(
        ScriptElementType.DIALOG,
        "Par ici ! (hurlant) Vite !",
        inline_segments=(InlineSegment(10, 19, ScriptElementType.INDICATION),),
    ),
    ScriptElement(ScriptElementType.CHARACTER, "Kergan"),
    ScriptElement(ScriptElementType.DIALOG, "Tout est bouché !"),
    ScriptElement(ScriptElementType.INDICATION, "Ils courent vers la navette"),
    ScriptElement(ScriptElementType.NOTE, "Ajouter une alarme ?"),
]


class PageLayoutDialog(QDialog):
    """Edit a layout; `get_page_layout()` gives the result, `is_deletion_requested` tells if Delete was chosen."""

    def __init__(self, page_layout: ScriptPageLayout, can_delete: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._page_layout = page_layout
        self.is_deletion_requested = False
        self.name_field = QLineEdit(page_layout.name)
        self.text_width_spin_box = _build_spin_box(
            page_layout.text_width, _MIN_TEXT_WIDTH_INCHES, _MAX_TEXT_WIDTH_INCHES
        )
        self._format_widgets: dict[object, dict[str, QWidget]] = {}
        self._text_formats: dict[ScriptElementType, TextFormat] = dict(page_layout.text_formats)
        self.preview_editor = ScriptEditor()
        self.preview_editor.setReadOnly(True)  # the sample's words stay; its lines can be clicked and formatted
        self.preview_editor.set_elements(_PREVIEW_ELEMENTS)
        self.preview_editor.cursorPositionChanged.connect(self._show_sample_format)
        self.format_toolbar = TextFormatToolbar()
        self.format_toolbar.text_format_chosen.connect(self._on_sample_format_chosen)
        self.format_toolbar.clear_requested.connect(self._on_sample_format_cleared)
        self.format_hint_label = QLabel()
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.delete_button = QPushButton()
        self.delete_button.clicked.connect(self._on_delete_clicked)
        self.button_box.addButton(self.delete_button, QDialogButtonBox.ButtonRole.DestructiveRole)
        self.delete_button.setVisible(can_delete)  # after addButton, which shows it
        self._build_layout()
        self.retranslate()
        self._update_preview()

    def get_page_layout(self) -> ScriptPageLayout:
        """The layout as set in the dialog."""
        formats = {element_type: self._read_element_format(element_type) for element_type in LAID_OUT_TYPES}
        return replace(
            self._page_layout,
            name=self.name_field.text().strip() or self._page_layout.name,
            text_width=self.text_width_spin_box.value(),
            formats=formats,
            speech_direction_format=self._read_element_format(_SPEECH_DIRECTION_ROW_KEY),
            tags={element_type: self._format_widgets[element_type]["tag"].text() for element_type in LAID_OUT_TYPES},
            text_formats=dict(self._text_formats),
        )

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Page layout"))
        self.delete_button.setText(self.tr("Delete layout"))
        self.name_label.setText(self.tr("Name:"))
        self.text_width_label.setText(self.tr("Text width (inches):"))
        self.format_hint_label.setText(
            self.tr("Click a line of the sample and format it: every line of its type takes it.")
        )
        column_titles = [
            self.tr("Line"),
            self.tr("Left indent"),
            self.tr("Right indent"),
            self.tr("Space above"),
            self.tr("CAPS"),
            self.tr("Bold"),
            self.tr("Italic"),
            self.tr("Underline"),
            self.tr("Tag"),
        ]
        for column_label, column_title in zip(self._column_labels, column_titles):
            column_label.setText(column_title)
        for row_key, row_label in self._row_labels.items():
            is_speech_direction_row = row_key == _SPEECH_DIRECTION_ROW_KEY
            row_label.setText(
                self.tr("Direction inside a speech") if is_speech_direction_row else get_type_name(row_key)
            )

    def _build_layout(self) -> None:
        self.name_label, self.text_width_label = QLabel(), QLabel()
        settings_layout = QFormLayout()
        settings_layout.addRow(self.name_label, self.name_field)
        settings_layout.addRow(self.text_width_label, self.text_width_spin_box)
        formats_grid = QGridLayout()
        self._column_labels = [QLabel() for _ in range(9)]
        for column_index, column_label in enumerate(self._column_labels):
            formats_grid.addWidget(column_label, 0, column_index)
        self._row_labels: dict[object, QLabel] = {}
        row_keys = (*LAID_OUT_TYPES, _SPEECH_DIRECTION_ROW_KEY)
        for row_index, row_key in enumerate(row_keys, start=1):
            self._add_format_row(formats_grid, row_index, row_key)
        self.text_width_spin_box.valueChanged.connect(self._update_preview)
        dialog_layout = QVBoxLayout(self)
        dialog_layout.addLayout(settings_layout)
        dialog_layout.addLayout(formats_grid)
        dialog_layout.addWidget(self.format_hint_label)
        dialog_layout.addWidget(self.format_toolbar)
        dialog_layout.addWidget(self.preview_editor, stretch=1)
        dialog_layout.addWidget(self.button_box)
        self.resize(900, 700)

    def _add_format_row(self, formats_grid: QGridLayout, row_index: int, row_key: object) -> None:
        """Widgets of one kind of line, filled with its current format."""
        is_speech_direction = row_key == _SPEECH_DIRECTION_ROW_KEY
        element_format = (
            self._page_layout.speech_direction_format
            if is_speech_direction
            else self._page_layout.formats.get(row_key, ElementPageFormat())
        )
        row_widgets: dict[str, QWidget] = {
            "left_indent": _build_spin_box(element_format.left_indent, 0, _MAX_INDENT_INCHES),
            "right_indent": _build_spin_box(element_format.right_indent, 0, _MAX_INDENT_INCHES),
            "space_above": _build_spin_box(element_format.space_above, 0, _MAX_SPACE_LINES),
        }
        for flag_field_name in _FLAG_FIELD_NAMES:
            flag_check_box = QCheckBox()
            flag_check_box.setChecked(getattr(element_format, flag_field_name))
            row_widgets[flag_field_name] = flag_check_box
        if not is_speech_direction:
            row_widgets["tag"] = QLineEdit(self._page_layout.tags.get(row_key, ""))
            row_widgets["tag"].setMaxLength(6)
        self._row_labels[row_key] = QLabel()
        formats_grid.addWidget(self._row_labels[row_key], row_index, 0)
        for column_index, row_widget in enumerate(row_widgets.values(), start=1):
            formats_grid.addWidget(row_widget, row_index, column_index)
            _connect_change(row_widget, self._update_preview)
        self._format_widgets[row_key] = row_widgets

    def _read_element_format(self, row_key: object) -> ElementPageFormat:
        row_widgets = self._format_widgets[row_key]
        base_format = (
            self._page_layout.speech_direction_format
            if row_key == _SPEECH_DIRECTION_ROW_KEY
            else self._page_layout.formats.get(row_key, ElementPageFormat())
        )
        return replace(
            base_format,
            left_indent=row_widgets["left_indent"].value(),
            right_indent=row_widgets["right_indent"].value(),
            space_above=row_widgets["space_above"].value(),
            **{flag_field_name: row_widgets[flag_field_name].isChecked() for flag_field_name in _FLAG_FIELD_NAMES},
        )

    def _update_preview(self, *_changed_value: object) -> None:
        self.preview_editor.set_page_layout(self.get_page_layout())
        self._show_sample_format()

    def _get_sample_line_type(self) -> ScriptElementType:
        return read_line_state(self.preview_editor.textCursor().block()).element_type

    def _on_sample_format_chosen(self, text_format: TextFormat) -> None:
        """The type of the sample line at the cursor takes the format (added to what it had)."""
        line_type = self._get_sample_line_type()
        self._text_formats[line_type] = self._text_formats.get(line_type, TextFormat()).merged_with(text_format)
        self._update_preview()

    def _on_sample_format_cleared(self) -> None:
        self._text_formats.pop(self._get_sample_line_type(), None)
        self._update_preview()

    def _show_sample_format(self) -> None:
        self.format_toolbar.show_format(
            self.preview_editor.get_shown_format_at_cursor(), self.preview_editor.document().defaultFont()
        )

    def _on_delete_clicked(self) -> None:
        self.is_deletion_requested = True
        self.accept()


def _build_spin_box(value: float, minimum: float, maximum: float) -> QDoubleSpinBox:
    spin_box = QDoubleSpinBox(minimum=minimum, maximum=maximum, singleStep=0.25, decimals=2)
    spin_box.setValue(value)
    return spin_box


def _connect_change(row_widget: QWidget, on_changed: Callable[..., None]) -> None:
    """Refresh the preview when any format widget changes."""
    if isinstance(row_widget, QDoubleSpinBox):
        row_widget.valueChanged.connect(on_changed)
    elif isinstance(row_widget, QCheckBox):
        row_widget.toggled.connect(on_changed)
    else:
        row_widget.textChanged.connect(on_changed)
