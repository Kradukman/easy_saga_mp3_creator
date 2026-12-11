"""Save the formatting of an episode as a layout: the questions asked, and what changes in the episode.

One popup for every line type formatted in several ways (`LayoutSaveChoicesDialog`): for each, the user chooses
the layout's format, and whether the lines formatted otherwise keep their own format or take the layout's. No
popup when each type has one format. Characters' and setups' formats all go to the layout. Nothing changes in
the episode until the layout is saved (the popups can be cancelled): `LayoutSavePlan` holds what to do then.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.core.episode.script.editing.layout_formats import (
    LineTypeFormat,
    build_layout_with_formatting,
    list_line_type_formats,
    without_whole_line_formats,
)
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout, with_type_formats
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import EpisodeFormatting, FormatRun, TextFormat
from easy_saga.ui.episode.script.line_type_presentation import get_type_name


@dataclass(frozen=True)
class LayoutSavePlan:
    """The layout to save, and the lines whose own formatting goes once it is saved (element index -> runs left)."""

    page_layout: ScriptPageLayout
    format_runs_by_element_index: dict[int, tuple[FormatRun, ...]]


# The answer for one line type: (the format the layout keeps, do the lines formatted otherwise take it).
LineTypeChoice = tuple[TextFormat, bool]


def plan_layout_save(
    parent: QWidget, base_layout: ScriptPageLayout, script_elements: list[ScriptElement], formatting: EpisodeFormatting
) -> LayoutSavePlan | None:
    """Ask the user what the layout keeps (one popup, only when a type has several formats); None when cancelled."""
    shown_type_formats = with_type_formats(base_layout, formatting.type_formats).text_formats
    formats_by_type = list_line_type_formats(script_elements, shown_type_formats)
    formats_to_choose = {element_type: formats for element_type, formats in formats_by_type.items() if len(formats) > 1}
    choices_by_type = ask_layout_save_choices(parent, formats_to_choose) if formats_to_choose else {}
    if choices_by_type is None:
        return None
    chosen_type_formats: dict[ScriptElementType, TextFormat] = {}
    format_runs_by_element_index: dict[int, tuple[FormatRun, ...]] = {}
    for element_type, type_formats in formats_by_type.items():
        chosen_format, is_layout_format_for_all = choices_by_type.get(
            element_type, (type_formats[0].text_format, False)
        )
        chosen_type_formats[element_type] = chosen_format
        removed_format = None if is_layout_format_for_all else chosen_format  # else only what became redundant
        format_runs_by_element_index.update(
            without_whole_line_formats(script_elements, element_type, shown_type_formats, removed_format)
        )
    page_layout = build_layout_with_formatting(
        base_layout, chosen_type_formats, formatting.character_formats, formatting.setup_formats
    )
    return LayoutSavePlan(page_layout, format_runs_by_element_index)


def ask_layout_save_choices(
    parent: QWidget, formats_by_type: dict[ScriptElementType, list[LineTypeFormat]]
) -> dict[ScriptElementType, LineTypeChoice] | None:
    """The one popup: for each type, its format in the layout and what the other lines do (None: cancelled)."""
    choices_dialog = LayoutSaveChoicesDialog(parent, formats_by_type)
    if not choices_dialog.exec():
        return None
    return choices_dialog.get_choices()


class LayoutSaveChoicesDialog(QDialog):
    """One row per line type formatted in several ways: the format to keep, and "the other lines take it"."""

    def __init__(self, parent: QWidget, formats_by_type: dict[ScriptElementType, list[LineTypeFormat]]) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Save layout"))
        self._formats_by_type = formats_by_type
        self.format_combos: dict[ScriptElementType, QComboBox] = {}
        self.take_layout_format_boxes: dict[ScriptElementType, QCheckBox] = {}
        rows_layout = QGridLayout()
        for row_index, (element_type, type_formats) in enumerate(formats_by_type.items()):
            format_combo = QComboBox()
            format_combo.addItems([_describe_line_type_format(type_format) for type_format in type_formats])
            take_layout_format_box = QCheckBox(self.tr("The other lines take it"))
            take_layout_format_box.setToolTip(self.tr("Unchecked: the lines formatted otherwise keep their format"))
            rows_layout.addWidget(QLabel(self.tr("{0} lines:").format(get_type_name(element_type))), row_index, 0)
            rows_layout.addWidget(format_combo, row_index, 1)
            rows_layout.addWidget(take_layout_format_box, row_index, 2)
            self.format_combos[element_type] = format_combo
            self.take_layout_format_boxes[element_type] = take_layout_format_box
        dialog_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dialog_buttons.accepted.connect(self.accept)
        dialog_buttons.rejected.connect(self.reject)
        style_state.set_primary_buttons(dialog_buttons)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(QLabel(self.tr("These line types are formatted in several ways. The layout keeps:")))
        dialog_layout.addLayout(rows_layout)
        dialog_layout.addWidget(dialog_buttons)

    def get_choices(self) -> dict[ScriptElementType, LineTypeChoice]:
        """Per line type, the format chosen and whether it goes into the layout."""
        return {
            element_type: (
                type_formats[self.format_combos[element_type].currentIndex()].text_format,
                self.take_layout_format_boxes[element_type].isChecked(),
            )
            for element_type, type_formats in self._formats_by_type.items()
        }


def describe_text_format(text_format: TextFormat) -> str:
    """A short description of a format: "bold, italic, color #c62828, Arial 14"."""
    parts = []
    for attribute_name, attribute_text in (
        ("is_bold", QCoreApplication.translate("LayoutSaving", "bold")),
        ("is_italic", QCoreApplication.translate("LayoutSaving", "italic")),
        ("is_underlined", QCoreApplication.translate("LayoutSaving", "underlined")),
        ("is_strikethrough", QCoreApplication.translate("LayoutSaving", "struck out")),
    ):
        if getattr(text_format, attribute_name):
            parts.append(attribute_text)
    if text_format.text_color:
        parts.append(QCoreApplication.translate("LayoutSaving", "color {0}").format(text_format.text_color))
    if text_format.background_color:
        parts.append(QCoreApplication.translate("LayoutSaving", "background {0}").format(text_format.background_color))
    font_parts = [
        part
        for part in (text_format.font_family, f"{text_format.font_size:g}" if text_format.font_size else "")
        if part
    ]
    if font_parts:
        parts.append(" ".join(font_parts))
    return ", ".join(parts) or QCoreApplication.translate("LayoutSaving", "no formatting")


def _describe_line_type_format(type_format: LineTypeFormat) -> str:
    """The format, and where it is: "bold — e.g. “Il sort” (2 lines)", or the format of all the lines of the type."""
    format_text = describe_text_format(type_format.text_format)
    if not type_format.line_count:
        return QCoreApplication.translate("LayoutSaving", "{0} — all the lines (the layout's format)").format(
            format_text
        )
    return QCoreApplication.translate("LayoutSaving", "{0} — e.g. “{1}” ({2} lines)").format(
        format_text, type_format.example_text, type_format.line_count
    )
