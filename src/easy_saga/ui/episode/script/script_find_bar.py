"""Find panel of the Script tab, like the one of a code editor: matches highlighted, "3 of 12", next / previous.

A panel floating over the top right of the text (it takes no room from the text or the navigator), shown
on demand: Cmd+F or the 🔍 button opens it, Esc or × closes it and clears the search. It searches the shown
script (the editor or the original text), ignoring case, in every line type or only in one (Scene, Character,
Dialog…). Enter goes to the next match, Shift+Enter to the previous one; from the text too, Cmd+G / Shift+Cmd+G
(F3 / Shift+F3 on Windows and Linux) go to the next / previous match. The matches are redrawn while
the text changes.
Replace: the ⇄ button (or Cmd+Option+F, Ctrl+H on Windows and Linux) shows a second row: "Replace with", Replace
(the current match, then the next one) and Replace all (one step of the undo history). The replacement takes the
format of the letters it replaces. Only in the editor: the original text cannot change.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence, QShowEvent, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.script.line_types import list_editable_types
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.fixed_shortcuts import REPLACE_SHORTCUT
from easy_saga.ui.common.line_type_presentation import build_type_icon, get_type_name
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.common.theme.style_state import set_style_role
from easy_saga.ui.episode.script.editor.editor_document import replace_document_ranges

_REFRESH_DELAY_MILLISECONDS = 150  # after the text changed: typing stays fluid in long scripts
_SEARCH_FIELD_WIDTH = 220
_PANEL_MARGIN = 8  # between the floating panel and the edges of the text area
_PARAGRAPH_SEPARATOR = "\u2029"  # Qt's line break in selected text: a selection over several lines
# Mac apps replace with Cmd+Option+F; Windows and Linux apps with Ctrl+H.
_REPLACE_SHORTCUT = QKeySequence(REPLACE_SHORTCUT)

ScriptTextWidget = QTextEdit | QPlainTextEdit  # the editor or the original text: both have set_find_selections


class ScriptFindBar(QFrame):
    """Search field, line-type filter, match count, previous / next and close buttons, floating over the text."""

    def __init__(self) -> None:
        super().__init__()
        set_style_role(self, "bar")  # a raised panel of the theme
        self.hide()  # shown on demand (focus_search, show_replace)
        self._container: QWidget | None = None  # the area the panel floats over (place_over)
        self._target: ScriptTextWidget | None = None
        self._match_ranges: list[tuple[int, int]] = []  # (start, end) positions in the document
        self._current_match_index = -1
        self._refresh_timer = QTimer(self, singleShot=True, interval=_REFRESH_DELAY_MILLISECONDS)
        self._refresh_timer.timeout.connect(self._refresh_matches)
        self.search_field = SearchField()
        self.search_field.setMinimumWidth(_SEARCH_FIELD_WIDTH)
        self.search_field.textChanged.connect(lambda _text: self._on_search_changed())
        self.search_field.installEventFilter(self)  # Enter / Shift+Enter / Esc
        self.type_combo = QComboBox()
        self.type_combo.currentIndexChanged.connect(lambda _index: self._on_search_changed())
        self.match_count_label = QLabel()
        self.previous_button = _build_tool_button("↑", self.go_to_previous_match)
        self.next_button = _build_tool_button("↓", self.go_to_next_match)
        # Added to the Script tab by its layout, so they work from the text as well as from the field.
        self.next_match_action = _build_shortcut_action(self, QKeySequence.StandardKey.FindNext, self.go_to_next_match)
        self.previous_match_action = _build_shortcut_action(
            self, QKeySequence.StandardKey.FindPrevious, self.go_to_previous_match
        )
        self.replace_toggle_button = _build_tool_button("⇄", self._on_replace_toggled)
        self.replace_toggle_button.setCheckable(True)
        self.replace_action = _build_shortcut_action(self, _REPLACE_SHORTCUT, self.show_replace)
        self.close_button = _build_tool_button("×", self.close_panel)
        self._build_replace_row()
        find_row = QHBoxLayout()
        for bar_widget in (
            self.replace_toggle_button,
            self.search_field,
            self.type_combo,
            self.match_count_label,
            self.previous_button,
            self.next_button,
            self.close_button,
        ):
            find_row.addWidget(bar_widget)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(spacing.SPACING_S, spacing.SPACING_XS, spacing.SPACING_XS, spacing.SPACING_XS)
        layout.setSpacing(spacing.SPACING_XS)
        layout.addLayout(find_row)
        layout.addWidget(self.replace_row)
        self._fill_type_combo()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate, on_palette_change=self._fill_type_combo)

    # ----- Public API -------------------------------------------------------

    def set_target(self, target: ScriptTextWidget) -> None:
        """Search this text from now on (the matches leave the previous one)."""
        if target is self._target:
            return
        if self._target is not None:
            self._target.set_find_selections([])
            self._target.document().contentsChanged.disconnect(self._refresh_timer.start)
        self._target = target
        target.document().contentsChanged.connect(self._refresh_timer.start)
        if self.isVisible():
            self._refresh_matches()

    def place_over(self, container: QWidget) -> None:
        """Float over the top right of `container` (not in its layout: the panel never widens it)."""
        self._container = container
        self.setParent(container)
        self.hide()
        container.installEventFilter(self)  # follows its resizes

    def focus_search(self) -> None:
        """Cmd+F: the panel opens, the selected words (on one line) become the search, ready to type."""
        self._show_panel()
        selected_text = self._target.textCursor().selectedText() if self._target is not None else ""
        if selected_text and _PARAGRAPH_SEPARATOR not in selected_text:
            self.search_field.setText(selected_text)
        self.search_field.selectAll()
        self.search_field.setFocus()

    def close_panel(self) -> None:
        """Esc in the panel or ×: no search any more, the panel closes and the focus goes back to the text."""
        self.search_field.clear()
        self.hide()
        if self._target is not None:
            self._target.setFocus()

    def go_to_next_match(self) -> None:
        """Go to the next match."""
        self._go_to_match(self._current_match_index + 1)

    def go_to_previous_match(self) -> None:
        """Go to the previous match."""
        self._go_to_match(self._current_match_index - 1)

    def get_match_count(self) -> int:
        """The number of matches."""
        return len(self._match_ranges)

    def show_replace(self) -> None:
        """Cmd+Option+F / Ctrl+H: the replace row, ready to type (the search first when it is empty)."""
        self._show_panel()
        self.replace_toggle_button.setChecked(True)
        self._on_replace_toggled()
        if self.search_field.text():
            self.replace_field.selectAll()
            self.replace_field.setFocus()
        else:
            self.focus_search()

    def replace_current_match(self) -> None:
        """Replace the current match, then go to the next one."""
        if not self._can_replace() or self._current_match_index < 0:
            return
        replaced_index = self._current_match_index
        match_start, match_end = self._match_ranges[replaced_index]
        replace_document_ranges(self._target.document(), [(match_start, match_end, self.replace_field.text())])
        self._refresh_matches()
        if self._match_ranges:
            self._go_to_match(min(replaced_index, len(self._match_ranges) - 1))

    def replace_all_matches(self) -> int:
        """Replace every match (of the chosen line type), in one step of the undo history; how many were replaced."""
        if not self._can_replace() or not self._match_ranges:
            return 0
        replaced_count = len(self._match_ranges)
        replacement = self.replace_field.text()
        replace_document_ranges(
            self._target.document(), [(start, end, replacement) for start, end in self._match_ranges]
        )
        self._refresh_matches()
        self.match_count_label.setText(self.tr("{0} replaced").format(replaced_count))
        return replaced_count

    # ----- Events -------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._container and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        if watched is self.search_field and event.type() == QEvent.Type.KeyPress:
            key_event: QKeyEvent = event
            if key_event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if key_event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.go_to_previous_match()
                else:
                    self.go_to_next_match()
                return True
            if key_event.key() == Qt.Key.Key_Escape:
                self.close_panel()
                return True
        return super().eventFilter(watched, event)

    def showEvent(self, event: QShowEvent) -> None:
        """Back on the Script tab: the text may have changed meanwhile."""
        super().showEvent(event)
        self._refresh_matches()

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.search_field.setPlaceholderText(self.tr("Find in the script"))
        self.previous_button.setToolTip(
            self.tr("Previous match (Shift+Enter, {0})").format(
                self.previous_match_action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            )
        )
        self.next_button.setToolTip(
            self.tr("Next match (Enter, {0})").format(
                self.next_match_action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            )
        )
        self.type_combo.setToolTip(self.tr("Search in every line type, or only in one"))
        self.type_combo.setAccessibleName(self.tr("Line types searched"))
        self.replace_toggle_button.setToolTip(
            self.tr("Replace ({0})").format(_REPLACE_SHORTCUT.toString(QKeySequence.SequenceFormat.NativeText))
        )
        self.close_button.setToolTip(self.tr("Close (Esc)"))
        self.replace_field.setPlaceholderText(self.tr("Replace with"))
        self.replace_field.setAccessibleName(self.tr("Replace with"))
        self.replace_button.setText(self.tr("Replace"))
        self.replace_all_button.setText(self.tr("Replace all"))
        self._fill_type_combo()
        self._update_match_count_label()

    # ----- Private ------------------------------------------------------------

    def _build_replace_row(self) -> None:
        self.replace_field = QLineEdit()
        self.replace_field.setMinimumWidth(_SEARCH_FIELD_WIDTH)
        self.replace_field.returnPressed.connect(self.replace_current_match)
        self.replace_button = QPushButton()
        self.replace_button.clicked.connect(self.replace_current_match)
        self.replace_all_button = QPushButton()
        self.replace_all_button.clicked.connect(self.replace_all_matches)
        self.replace_row = QWidget()
        replace_layout = QHBoxLayout(self.replace_row)
        replace_layout.setContentsMargins(0, 0, 0, 0)
        replace_layout.addSpacing(self.replace_toggle_button.sizeHint().width())  # under the search field
        for replace_widget in (self.replace_field, self.replace_button, self.replace_all_button):
            replace_layout.addWidget(replace_widget)
        replace_layout.addStretch()
        self.replace_row.setVisible(False)

    def _show_panel(self) -> None:
        self.show()
        self._place()

    def _place(self) -> None:
        """Top right of the container, left of its vertical scroll bar; never wider than the container."""
        if self._container is None:
            return
        self.adjustSize()
        scroll_bar_width = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        panel_width = min(self.sizeHint().width(), self._container.width() - 2 * _PANEL_MARGIN)
        panel_x = max(self._container.width() - panel_width - _PANEL_MARGIN - scroll_bar_width, 0)
        self.setGeometry(panel_x, _PANEL_MARGIN, panel_width, self.sizeHint().height())
        self.raise_()

    def _on_replace_toggled(self) -> None:
        self.replace_row.setVisible(self.replace_toggle_button.isChecked())
        self._update_replace_buttons()
        if self.isVisible():
            self._place()  # the panel grows down by the replace row

    def _can_replace(self) -> bool:
        """Only an editable text can change (the editor, not the read view or the original text)."""
        return self._target is not None and not self._target.isReadOnly()

    def _update_replace_buttons(self) -> None:
        can_replace = self._can_replace()
        for replace_widget in (self.replace_field, self.replace_button, self.replace_all_button):
            replace_widget.setEnabled(can_replace)
        self.replace_row.setToolTip("" if can_replace else self.tr("Click the script to edit it, then replace"))

    def _fill_type_combo(self) -> None:
        """All types, then one item per type with its color (the choice is kept)."""
        chosen_type = self.type_combo.currentData()
        is_dark = is_dark_palette(self.palette())
        with QSignalBlocker(self.type_combo):
            self.type_combo.clear()
            self.type_combo.addItem(self.tr("All types"), None)
            for element_type in list_editable_types():
                self.type_combo.addItem(
                    build_type_icon(element_type, is_dark), get_type_name(element_type), element_type
                )
            self.type_combo.setCurrentIndex(max(self.type_combo.findData(chosen_type), 0))

    def _on_search_changed(self) -> None:
        """New search or filter: go to the first match from the cursor, as you type."""
        self._current_match_index = -1
        self._refresh_matches()
        if self._match_ranges:
            self._go_to_match(self._current_match_index)

    def _refresh_matches(self) -> None:
        """Find every match again (the search, the filter or the text changed) and draw them."""
        if self._target is None or not self.isVisible():
            return
        self._match_ranges = self._find_match_ranges(self.search_field.text())
        if self._current_match_index < 0 or self._current_match_index >= len(self._match_ranges):
            self._current_match_index = self._find_first_match_after_cursor()
        self._draw_matches()
        self._update_match_count_label()
        self._update_replace_buttons()  # the editor may have become read-only (read view) or editable

    def _find_match_ranges(self, search_text: str) -> list[tuple[int, int]]:
        """(start, end) of each match of the chosen line type, in reading order."""
        if not search_text:
            return []
        chosen_type: ScriptElementType | None = self.type_combo.currentData()
        document = self._target.document()
        match_ranges = []
        match_cursor = document.find(search_text, 0)
        while not match_cursor.isNull():
            if chosen_type is None or self._get_type_at(match_cursor.selectionStart()) == chosen_type:
                match_ranges.append((match_cursor.selectionStart(), match_cursor.selectionEnd()))
            match_cursor = document.find(search_text, match_cursor, QTextDocument.FindFlag(0))
        return match_ranges

    def _get_type_at(self, document_position: int) -> ScriptElementType | None:
        block = self._target.document().findBlock(document_position)
        return self._target.get_type_at(block.blockNumber(), document_position - block.position())

    def _find_first_match_after_cursor(self) -> int:
        if not self._match_ranges:
            return -1
        cursor_position = self._target.textCursor().selectionStart()
        return next((index for index, (start, _end) in enumerate(self._match_ranges) if start >= cursor_position), 0)

    def _go_to_match(self, match_index: int) -> None:
        """Select a match in the text (wrapping at both ends) and scroll to it."""
        if not self._match_ranges:
            return
        self._current_match_index = match_index % len(self._match_ranges)
        start, end = self._match_ranges[self._current_match_index]
        match_cursor = QTextCursor(self._target.document())
        match_cursor.setPosition(start)
        match_cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self._target.setTextCursor(match_cursor)
        self._target.ensureCursorVisible()
        self._draw_matches()
        self._update_match_count_label()

    def _draw_matches(self) -> None:
        tokens = current_tokens()
        find_selections = []
        for match_index, (start, end) in enumerate(self._match_ranges):
            match_selection = QTextEdit.ExtraSelection()
            match_selection.cursor = QTextCursor(self._target.document())
            match_selection.cursor.setPosition(start)
            match_selection.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            is_current = match_index == self._current_match_index
            match_selection.format.setBackground(tokens.color("match_current" if is_current else "match"))
            match_selection.format.setForeground(tokens.color("match_text"))
            find_selections.append(match_selection)
        self._target.set_find_selections(find_selections)

    def _update_match_count_label(self) -> None:
        if not self.search_field.text():
            self.match_count_label.setText("")
        elif not self._match_ranges:
            self.match_count_label.setText(self.tr("No results"))
        else:
            self.match_count_label.setText(
                self.tr("{0} of {1}").format(self._current_match_index + 1, len(self._match_ranges))
            )


def _build_tool_button(text: str, on_clicked: Callable[[], None]) -> QToolButton:
    tool_button = QToolButton(autoRaise=True)
    tool_button.setText(text)
    tool_button.clicked.connect(on_clicked)
    return tool_button


def _build_shortcut_action(
    find_bar: ScriptFindBar, shortcut: QKeySequence | QKeySequence.StandardKey, on_triggered: Callable[[], None]
) -> QAction:
    shortcut_action = QAction(find_bar)
    shortcut_action.setShortcut(shortcut)
    shortcut_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut_action.triggered.connect(on_triggered)
    return shortcut_action
