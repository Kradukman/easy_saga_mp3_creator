"""Save the formatting of an episode as a layout: the questions asked, and what changes in the episode.

For each line type formatted in several ways, the user chooses the layout's format, then whether the
lines formatted otherwise keep their own format or take the layout's. Characters' and setups' formats
all go to the layout. Nothing changes in the episode until the layout is saved (the popup can be
cancelled): `LayoutSavePlan` holds what to do then.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QInputDialog, QMessageBox, QWidget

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


def plan_layout_save(
    parent: QWidget, base_layout: ScriptPageLayout, script_elements: list[ScriptElement], formatting: EpisodeFormatting
) -> LayoutSavePlan | None:
    """Ask the user what the layout keeps; None when a question is cancelled."""
    shown_type_formats = with_type_formats(base_layout, formatting.type_formats).text_formats
    chosen_type_formats: dict[ScriptElementType, TextFormat] = {}
    format_runs_by_element_index: dict[int, tuple[FormatRun, ...]] = {}
    for element_type, type_formats in list_line_type_formats(script_elements, shown_type_formats).items():
        chosen_format = (
            type_formats[0].text_format
            if len(type_formats) == 1
            else ask_line_type_format(parent, element_type, type_formats)
        )
        if chosen_format is None:
            return None
        chosen_type_formats[element_type] = chosen_format
        is_layout_format_for_all = len(type_formats) > 1 and ask_other_lines_take_layout_format(parent, element_type)
        removed_format = None if is_layout_format_for_all else chosen_format  # else only what became redundant
        format_runs_by_element_index.update(
            without_whole_line_formats(script_elements, element_type, shown_type_formats, removed_format)
        )
    page_layout = build_layout_with_formatting(
        base_layout, chosen_type_formats, formatting.character_formats, formatting.setup_formats
    )
    return LayoutSavePlan(page_layout, format_runs_by_element_index)


def ask_line_type_format(
    parent: QWidget, element_type: ScriptElementType, type_formats: list[LineTypeFormat]
) -> TextFormat | None:
    """Which of the type's formats the layout keeps (None: cancelled)."""
    type_name = get_type_name(element_type)
    choices = [_describe_line_type_format(type_format) for type_format in type_formats]
    chosen_choice, is_accepted = QInputDialog.getItem(
        parent,
        QCoreApplication.translate("LayoutSaving", "Save layout"),
        QCoreApplication.translate(
            "LayoutSaving", "{0} lines are formatted in several ways. Which format does the layout keep?"
        ).format(type_name),
        choices,
        0,
        False,
    )
    return type_formats[choices.index(chosen_choice)].text_format if is_accepted else None


def ask_other_lines_take_layout_format(parent: QWidget, element_type: ScriptElementType) -> bool:
    """True: the lines formatted otherwise take the layout's format; False: they keep theirs."""
    type_name = get_type_name(element_type)
    question_box = QMessageBox(parent)
    question_box.setWindowTitle(QCoreApplication.translate("LayoutSaving", "Save layout"))
    question_box.setText(
        QCoreApplication.translate("LayoutSaving", "The other {0} lines have their own format.").format(type_name)
    )
    keep_button = question_box.addButton(
        QCoreApplication.translate("LayoutSaving", "They keep their own format"), QMessageBox.ButtonRole.RejectRole
    )
    question_box.addButton(
        QCoreApplication.translate("LayoutSaving", "They take the layout's format"), QMessageBox.ButtonRole.AcceptRole
    )
    question_box.setDefaultButton(keep_button)
    question_box.exec()
    return question_box.clickedButton() is not keep_button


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
