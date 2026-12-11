"""The editor's page layout and the user's formatting: choose a layout, format letters, save the layout.

`ScriptLayoutController` connects the editor, its toolbar (layout list) and the formatting toolbar to
`ScriptFormatting` (where formats go). It applies the chosen layout with the episode's changes, asks before
giving those changes up, and runs "Save layout" (questions, then the layout popup opened by the window).
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QMessageBox, QWidget

from easy_saga.core.episode.script.editing.page_layouts import (
    CUSTOM_LAYOUT_KEY_PREFIX,
    ScriptPageLayout,
    with_type_formats,
)
from easy_saga.core.episode.script.text_format import EpisodeFormatting, TextFormat
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.editor.script_editor_toolbar import ScriptEditorToolbar
from easy_saga.ui.episode.script.editor.text_format_toolbar import TextFormatToolbar
from easy_saga.ui.episode.script.format_scope_choice import FormatScopeChoice
from easy_saga.ui.episode.script.layout_saving import LayoutSavePlan, plan_layout_save
from easy_saga.ui.episode.script.script_formatting import ScriptFormatting


class ScriptLayoutController(QObject):
    """Drives the formatting toolbar and owns `ScriptFormatting`; `changed` when the layout or formatting changed."""

    changed = Signal()  # the episode's layout or formatting changed: save the episode
    layout_editing_requested = Signal(object, bool)  # (layout, is_new): the window opens the layout popup

    def __init__(
        self,
        parent_widget: QWidget,
        script_editor: ScriptEditor,
        editor_toolbar: ScriptEditorToolbar,
        format_tools: tuple[TextFormatToolbar, FormatScopeChoice],
        list_speakers_of_element: Callable[[int], list[str]],
    ) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._script_editor = script_editor
        self._editor_toolbar = editor_toolbar
        self._shown_layout_key = editor_toolbar.get_page_layout().key
        # A "Save layout" waiting for the popup to save the layout (None when there is none).
        self._pending_layout_save: LayoutSavePlan | None = None
        self.text_format_toolbar, self._format_scope_choice = format_tools
        self.script_formatting = ScriptFormatting(script_editor, list_speakers_of_element, parent_widget)
        self._format_scope_choice.target_chosen.connect(self._on_format_target_chosen)
        script_editor.selectionChanged.connect(self.show_format_targets)
        self.script_formatting.formatting_changed.connect(self._on_formatting_changed)
        self.text_format_toolbar.text_format_chosen.connect(self._on_text_format_chosen)
        self.text_format_toolbar.clear_requested.connect(self._on_clear_format_requested)
        script_editor.text_format_requested.connect(self._on_text_format_chosen)
        script_editor.cursorPositionChanged.connect(self.show_format_at_cursor)
        editor_toolbar.page_layout_changed.connect(self._on_page_layout_changed)
        editor_toolbar.layout_editing_requested.connect(self._on_layout_editing_requested)
        editor_toolbar.layout_save_requested.connect(self._on_layout_save_requested)
        editor_toolbar.layout_changes_reset_requested.connect(self.script_formatting.reset_type_formats)

    def load(self, page_layout_key: str, formatting: EpisodeFormatting) -> None:
        """A saved episode: its layout and its formatting."""
        self._editor_toolbar.select_page_layout(page_layout_key)
        self.script_formatting.set_formatting(formatting)
        self.apply_page_layout()

    def set_custom_layouts(self, custom_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own page layouts; the chosen one is applied again."""
        self._editor_toolbar.set_custom_layouts(custom_layouts)
        self.apply_page_layout()

    def show_page_layout(self, layout_key: str) -> None:
        """Use this layout (e.g. one the user just created, maybe from the episode's formatting)."""
        if self._pending_layout_save is not None:
            self._finish_layout_save()  # the formatting is in the layout now
        elif layout_key != self._editor_toolbar.get_page_layout().key:
            self.script_formatting.reset_type_formats()  # given up by choosing another layout
        self._editor_toolbar.select_page_layout(layout_key)
        self.apply_page_layout()
        self.changed.emit()

    def apply_page_layout(self) -> None:
        """The chosen layout, with the episode's changes to it, in the editor."""
        chosen_layout = self._editor_toolbar.get_page_layout()
        self._shown_layout_key = chosen_layout.key
        self._script_editor.set_page_layout(
            with_type_formats(chosen_layout, self.script_formatting.formatting.type_formats)
        )
        self.script_formatting.set_layout(chosen_layout)
        self._editor_toolbar.set_layout_modified(self.script_formatting.formatting.is_layout_modified)
        self.show_format_at_cursor()

    def show_format_at_cursor(self) -> None:
        """The toolbar shows the letters' format; the display font where no font or size was chosen."""
        self.text_format_toolbar.show_format(
            self._script_editor.get_shown_format_at_cursor(), self._editor_toolbar.get_script_font()
        )
        self.show_format_targets()

    def show_format_targets(self) -> None:
        """The "Apply to" list offers the targets of the selection, the user's choice (or the nearest) selected."""
        targets = self.script_formatting.list_targets_at_cursor()
        self._format_scope_choice.set_targets(targets, self.script_formatting.get_effective_target(targets))

    def _on_format_target_chosen(self, target_key: str) -> None:
        self.script_formatting.chosen_target = target_key

    def get_pdf_look(self) -> tuple[ScriptPageLayout, QFont, dict[str, TextFormat], dict[str, TextFormat]]:
        """The editor's layout, font and character formats: the PDF looks like the editor."""
        name_formats, cue_formats = self.script_formatting.get_drawn_name_formats()
        return self._script_editor.get_page_layout(), self._editor_toolbar.get_script_font(), name_formats, cue_formats

    def _on_page_layout_changed(self, page_layout: ScriptPageLayout) -> None:
        """Another layout chosen in the list: the episode's changes to the previous one are given up (asked first,
        with "Save layout…" to keep them: the user then picks the other layout again)."""
        if self.script_formatting.formatting.is_layout_modified and page_layout.key != self._shown_layout_key:
            answer = self._ask_about_layout_changes()
            if answer != QMessageBox.StandardButton.Discard:
                self._editor_toolbar.select_page_layout(self._shown_layout_key)
                if answer == QMessageBox.StandardButton.Save:
                    self._on_layout_save_requested(is_new=False)
                return
            self.script_formatting.reset_type_formats()
        self.apply_page_layout()
        self.changed.emit()

    def _ask_about_layout_changes(self) -> QMessageBox.StandardButton:
        """Save (the layout popup), Discard (the changes go) or Cancel (stay on the layout)."""
        question_box = QMessageBox(
            QMessageBox.Icon.Question,
            self.tr("Change the layout?"),
            self.tr("The changes made to the layout in this episode will be lost, unless you save them as a layout."),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            self._parent_widget,
        )
        question_box.button(QMessageBox.StandardButton.Save).setText(self.tr("Save layout…"))
        question_box.setDefaultButton(QMessageBox.StandardButton.Save)
        return QMessageBox.StandardButton(question_box.exec())

    def _on_text_format_chosen(self, text_format: TextFormat) -> None:
        self.script_formatting.apply_text_format(text_format)
        self.show_format_at_cursor()

    def _on_clear_format_requested(self) -> None:
        self._script_editor.clear_user_format()
        self.show_format_at_cursor()

    def _on_formatting_changed(self) -> None:
        """A rule changed (a character, a setup, a line type): draw it and save the episode."""
        self.apply_page_layout()
        self.changed.emit()

    def _on_layout_save_requested(self, is_new: bool) -> None:
        """Save layout / Save as a new layout…: the questions, then the popup (from the window) on the result.

        A built-in layout cannot change: its save makes a new layout. The episode changes only once the popup
        saves the layout (`show_page_layout`); a cancelled popup changes nothing.
        """
        self._script_editor.flush_pending_change()
        base_layout = self._editor_toolbar.get_page_layout()
        layout_save_plan = plan_layout_save(
            self._parent_widget, base_layout, self._script_editor.get_elements(), self.script_formatting.formatting
        )
        if layout_save_plan is None:
            return
        self._pending_layout_save = layout_save_plan
        is_new = is_new or not base_layout.key.startswith(CUSTOM_LAYOUT_KEY_PREFIX)
        self.layout_editing_requested.emit(layout_save_plan.page_layout, is_new)

    def _on_layout_editing_requested(self, page_layout: ScriptPageLayout, is_new: bool) -> None:
        """New layout… / Edit this layout…: not a save of the episode's formatting."""
        self._pending_layout_save = None
        self.layout_editing_requested.emit(page_layout, is_new)

    def _finish_layout_save(self) -> None:
        """The layout has the episode's formatting now: the episode's own rules and redundant line formats go."""
        format_runs_by_element_index = self._pending_layout_save.format_runs_by_element_index
        self._pending_layout_save = None
        self.script_formatting.clear_formatting()
        if format_runs_by_element_index:
            self._script_editor.set_element_format_runs(format_runs_by_element_index)
            self._script_editor.flush_pending_change()
