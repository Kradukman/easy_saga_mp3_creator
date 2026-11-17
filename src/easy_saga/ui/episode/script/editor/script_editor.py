"""WYSIWYG script editor: one typed element per line, Return / Tab to move between types.

- Return: Character -> Dialog, Dialog -> Character, a direction -> back to its origin type
  (see `core/episode/script/editing/element_type_navigation.py`); in the middle of a line, a split.
- Tab / Shift+Tab: cycles the type of the line (origin, Indication, Sound design, Music);
  with selected words in a dialog, cycles their type; with selected lines, their type.
- Character lines propose the known character names.
- In the "original formatting" layout, Ctrl+B / Ctrl+I / Ctrl+U format the selected words.
- Copy / Cut / Paste keep the type of each line, also from one episode to another.
- Esc asks for the read view. In the read view (read-only, no type column) a click asks to edit there.
The page layout (indents, capitals…) comes from `core/episode/script/editing/page_layouts.py`.
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QMimeData, QPoint, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QTextBlock,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QCompleter, QMenu, QTextEdit

from easy_saga.core.episode.script.editing.element_type_navigation import (
    get_next_inline_type,
    get_next_selection_type,
    get_next_type_in_cycle,
    get_origin_of_new_line,
    get_origin_type,
    get_type_after_return,
)
from easy_saga.core.episode.script.editing.script_element_clipboard import (
    ELEMENTS_MIME_TYPE,
    clip_element,
    read_elements_json,
    write_elements_json,
)
from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.editing.script_elements import DIRECTION_TYPES, InlineSegment, ScriptElement
from easy_saga.ui.episode.script.change_type_menu import build_change_type_menu
from easy_saga.ui.episode.script.script_highlighter import build_highlight_selections
from easy_saga.ui.episode.script.script_text_view import is_cue_pick_click
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    SOURCE_BOLD_PROPERTY,
    SOURCE_ITALIC_PROPERTY,
    SOURCE_UNDERLINED_PROPERTY,
    EditorLineState,
    build_inline_type_format,
    build_source_run_format,
    keep_source_layout,
    build_user_format,
    list_format_runs,
    list_inline_ranges,
    list_source_runs,
    read_inline_type,
    read_line_state,
    without_user_format,
    write_line_state,
)
from easy_saga.ui.episode.script.editor.element_type_gutter import GUTTER_WIDTH, ElementTypeGutter
from easy_saga.ui.episode.script.editor.script_editor_highlighter import ScriptEditorHighlighter, read_shown_format
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout, get_element_page_format
from easy_saga.ui.episode.script.editor.script_page_layouts import get_default_script_font

_CHANGE_DEBOUNCE_MILLISECONDS = 500
_RETURN_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
_COMPLETER_KEYS = (*_RETURN_KEYS, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
# Types whose own words cannot be typed differently (only dialogs have "(whispering)" parts).
_TYPES_WITH_INLINE_PARTS = (ScriptElementType.DIALOG,)
# Indent of a line indented in the source file, in the original formatting layout (inches).
_SOURCE_INDENT_INCHES = 0.5
# Shortcut -> source formatting property it switches on and off (original formatting only).
_SOURCE_FORMAT_SHORTCUTS = (
    (QKeySequence.StandardKey.Bold, SOURCE_BOLD_PROPERTY),
    (QKeySequence.StandardKey.Italic, SOURCE_ITALIC_PROPERTY),
    (QKeySequence.StandardKey.Underline, SOURCE_UNDERLINED_PROPERTY),
)
# Shortcut -> attribute of the user's format it switches (the other layouts).
_USER_FORMAT_SHORTCUTS = (
    (QKeySequence.StandardKey.Bold, "is_bold"),
    (QKeySequence.StandardKey.Italic, "is_italic"),
    (QKeySequence.StandardKey.Underline, "is_underlined"),
)
# Called with the context menu, the element index under the cursor and the offset in its text.
ContextMenuExtender = Callable[[QMenu, int, int], None]


class ScriptEditor(QTextEdit):
    """Edits a list of ScriptElement; emits `elements_changed` 0.5 s after the user stops typing."""

    elements_changed = Signal()
    current_type_changed = Signal(object)  # ScriptElementType of the line (or words) at the cursor
    read_requested = Signal()  # Esc: leave the editor for the read view
    edit_requested = Signal()  # read view clicked: edit there (the cursor is already at the click)
    cue_pick_requested = Signal(int)  # Shift+Cmd/Ctrl-click on a Character line: element index to pick or unpick
    line_clicked = Signal(int)  # click without Shift: element index (-1 on an empty line)
    picks_clear_requested = Signal()  # Esc while lines are picked
    text_format_requested = Signal(object)  # TextFormat: Cmd+B / I / U on a selection (the owner applies it)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptRichText(False)
        self.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        self.setViewportMargins(GUTTER_WIDTH, 0, 0, 0)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._page_layout = US_PODCAST_LAYOUT
        self._highlighter = ScriptEditorHighlighter(self.document())
        self._gutter = ElementTypeGutter(self)
        self._change_timer = QTimer(self, singleShot=True, interval=_CHANGE_DEBOUNCE_MILLISECONDS)
        self._change_timer.timeout.connect(self.elements_changed)
        self.document().contentsChanged.connect(self._change_timer.start)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._character_names_model = QStringListModel(self)
        self._completer = self._build_completer()
        self._context_menu_extender: ContextMenuExtender | None = None
        self._read_only_menu_actions: list[QAction] = []
        self.has_picked_lines = False  # set by the owner, which keeps and draws the picked Character lines
        # Extra selections: the character highlight (and picks), then the matches of the find bar on top.
        self._highlight_selections: list[QTextEdit.ExtraSelection] = []
        self._find_selections: list[QTextEdit.ExtraSelection] = []
        self.set_script_font(get_default_script_font())

    # ----- Content ------------------------------------------------------------

    def set_elements(self, script_elements: list[ScriptElement]) -> None:
        """Show these elements (an empty script starts with a Scene line); clears undo history."""
        lines_to_show = script_elements or [ScriptElement(ScriptElementType.SCENE, "")]
        self.document().clear()
        insert_cursor = QTextCursor(self.document())
        for line_number, script_element in enumerate(lines_to_show):
            if line_number:
                insert_cursor.insertBlock()
            insert_cursor.setBlockFormat(self._build_block_format(_build_line_state(script_element)))
            self._insert_text_with_inline_parts(insert_cursor, script_element)
            self._apply_runs(insert_cursor.block(), script_element)
        self._change_timer.stop()  # loading is not an edit
        self.document().clearUndoRedoStacks()
        self.document().setModified(False)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def replace_element_texts(self, new_text_by_element_index: dict[int, str]) -> None:
        """Replace the whole text of these elements (lines keep their type), in one step of the undo history."""
        element_blocks = self._list_element_blocks()
        edit_cursor = QTextCursor(self.document())
        edit_cursor.beginEditBlock()
        # From the end, so the positions of the blocks still to change do not move.
        for element_index in sorted(new_text_by_element_index, reverse=True):
            if element_index >= len(element_blocks):
                continue
            block = element_blocks[element_index]
            edit_cursor.setPosition(block.position() + 1)
            first_character_format = edit_cursor.charFormat()
            edit_cursor.setPosition(block.position())
            edit_cursor.setPosition(block.position() + len(block.text()), QTextCursor.MoveMode.KeepAnchor)
            edit_cursor.insertText(new_text_by_element_index[element_index], first_character_format)
        edit_cursor.endEditBlock()

    def get_elements(self) -> list[ScriptElement]:
        """The typed lines of the editor (empty lines are left out)."""
        script_elements = []
        block = self.document().firstBlock()
        while block.isValid():
            if block.text().strip():
                script_elements.append(_build_element_from_block(block))
            block = block.next()
        return script_elements

    # ----- Clipboard (and drag and drop of text) --------------------------------

    def createMimeDataFromSelection(self) -> QMimeData:
        """Plain text for other apps, plus the selected lines as typed elements for the script editors."""
        # A plain QMimeData: Qt's own one lists fixed formats, so the clipboard would drop the elements.
        mime_data = QMimeData()
        mime_data.setText(self.textCursor().selection().toPlainText())
        mime_data.setData(ELEMENTS_MIME_TYPE, write_elements_json(self._list_selected_elements()).encode("utf-8"))
        return mime_data

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        return source.hasFormat(ELEMENTS_MIME_TYPE) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source: QMimeData) -> None:
        """Paste copied script lines with their types; anything else as plain text."""
        pasted_elements = []
        if source.hasFormat(ELEMENTS_MIME_TYPE):
            pasted_elements = read_elements_json(bytes(source.data(ELEMENTS_MIME_TYPE)).decode("utf-8"))
        if pasted_elements:
            self._insert_elements(pasted_elements)
        else:
            super().insertFromMimeData(source)

    def _list_selected_elements(self) -> list[ScriptElement]:
        """Each line touched by the selection, cut to the selected part (first and last lines)."""
        text_cursor = self.textCursor()
        selection_start, selection_end = text_cursor.selectionStart(), text_cursor.selectionEnd()
        selected_elements = []
        block = self.document().findBlock(selection_start)
        while block.isValid() and block.position() <= selection_end:
            start_in_line = max(selection_start - block.position(), 0)
            end_in_line = min(selection_end - block.position(), len(block.text()))
            selected_elements.append(clip_element(_build_element_from_block(block), start_in_line, end_in_line))
            block = block.next()
        return selected_elements

    def _insert_elements(self, script_elements: list[ScriptElement]) -> None:
        """Insert typed lines at the cursor, in one undo step.

        The first one joins the cursor's line (an empty line takes its type, like typing in it);
        each next one is a new line of its own type. Text after the cursor follows the last one.
        """
        insert_cursor = self.textCursor()
        insert_cursor.beginEditBlock()
        insert_cursor.removeSelectedText()
        first_element = script_elements[0]
        if not insert_cursor.block().text():
            insert_cursor.setBlockFormat(self._build_block_format(_build_line_state(first_element)))
            self._insert_text_with_inline_parts(insert_cursor, first_element)
            self._apply_runs(insert_cursor.block(), first_element)
        else:
            self._insert_text_with_inline_parts(insert_cursor, replace(first_element, runs=(), format_runs=()))
        for script_element in script_elements[1:]:
            insert_cursor.insertBlock(self._build_block_format(_build_line_state(script_element)), QTextCharFormat())
            self._insert_text_with_inline_parts(insert_cursor, script_element)
            self._apply_runs(insert_cursor.block(), script_element)
        insert_cursor.endEditBlock()
        self.setTextCursor(insert_cursor)

    def flush_pending_change(self) -> None:
        """Emit `elements_changed` now if the user typed less than 0.5 s ago (before saving)."""
        if self._change_timer.isActive():
            self._change_timer.stop()
            self.elements_changed.emit()

    def set_read_only_view(self, is_read_only: bool) -> None:
        """Read view: same formatting, no typing and no type column (the margin stays: no text jump)."""
        self.setReadOnly(is_read_only)
        self._gutter.setVisible(not is_read_only)
        if is_read_only:
            self._completer.popup().hide()

    def set_read_only_menu_actions(self, actions: list[QAction]) -> None:
        """Actions added at the end of the context menu of the read view (e.g. Show original)."""
        self._read_only_menu_actions = actions

    def set_context_menu_extender(self, context_menu_extender: ContextMenuExtender) -> None:
        """Let the owner add actions about the element under the cursor to the context menu."""
        self._context_menu_extender = context_menu_extender

    def go_to_element(self, element_index: int) -> None:
        """Put the cursor at the start of the n-th non-empty line (an element of `get_elements`)."""
        non_empty_line_count = 0
        block = self.document().firstBlock()
        while block.isValid():
            if block.text().strip():
                if non_empty_line_count == element_index:
                    self.setTextCursor(QTextCursor(block))
                    self.ensureCursorVisible()
                    return
                non_empty_line_count += 1
            block = block.next()

    def set_highlight_ranges(self, element_ranges: list[HighlightRange]) -> None:
        """Color these parts of the elements (the highlighted characters' names); `line_index` is the element index."""
        element_blocks = self._list_element_blocks()
        self._highlight_selections = build_highlight_selections(
            element_ranges,
            lambda element_index: element_blocks[element_index] if element_index < len(element_blocks) else QTextBlock(),
        )
        self.setExtraSelections(self._highlight_selections + self._find_selections)

    def set_find_selections(self, find_selections: list[QTextEdit.ExtraSelection]) -> None:
        """The matches of the find bar, drawn over the character highlight."""
        self._find_selections = find_selections
        self.setExtraSelections(self._highlight_selections + self._find_selections)

    def get_type_at(self, block_number: int, position_in_block: int) -> ScriptElementType | None:
        """The type of the text at this place: its inline type (a sound in a dialog line), else its line's type."""
        block = self.document().findBlockByNumber(block_number)
        if not block.isValid():
            return None
        for start, end, inline_type in list_inline_ranges(block):
            if start <= position_in_block < end:
                return inline_type
        return read_line_state(block).element_type

    def set_name_formats(self, character_formats: dict[str, TextFormat], cue_formats: dict[str, TextFormat]) -> None:
        """Formats of characters' names in cue lines (by normalized name) and of whole cues (by normalized cue text)."""
        self._highlighter.set_name_formats(character_formats, cue_formats)
        self._rehighlight_without_change()

    def _rehighlight_without_change(self) -> None:
        """Draw every line again; re-highlighting signals a document change, which is not an edit."""
        was_modified = self.document().isModified()
        is_change_pending = self._change_timer.isActive()
        self._highlighter.rehighlight()
        self.document().setModified(was_modified)
        if not is_change_pending:
            self._change_timer.stop()

    def get_element_text(self, element_index: int) -> str:
        """The text of an element ("" when there is no such element)."""
        element_blocks = self._list_element_blocks()
        return element_blocks[element_index].text() if 0 <= element_index < len(element_blocks) else ""

    def get_current_element_index(self) -> int:
        """The element (non-empty line) of the cursor."""
        return _get_element_index(self.textCursor().block())

    def get_element_index_of(self, block: QTextBlock) -> int:
        """The element (non-empty line) of a block; an empty block gives the next element's index."""
        return _get_element_index(block)

    def _list_element_blocks(self) -> list[QTextBlock]:
        """The non-empty blocks, in order: block n of this list is element n of `get_elements`."""
        element_blocks = []
        block = self.document().firstBlock()
        while block.isValid():
            if block.text().strip():
                element_blocks.append(block)
            block = block.next()
        return element_blocks

    def set_character_names(self, character_names: tuple[str, ...]) -> None:
        """Names proposed while typing a Character line."""
        self._character_names_model.setStringList(list(character_names))

    def get_current_type(self) -> ScriptElementType:
        """Type of the words at the cursor if typed, else of its line."""
        text_cursor = self.textCursor()
        inline_type = read_inline_type(text_cursor.charFormat())
        return inline_type or read_line_state(text_cursor.block()).element_type

    # ----- Layout and font ----------------------------------------------------

    def set_page_layout(self, page_layout: ScriptPageLayout) -> None:
        """Lay out every line with this layout (the undo history is reset: indents are document formats).

        A layout that only changes the text formats of line types (the user's formatting) is just drawn
        again: no line is laid out again and the undo history stays.
        """
        is_only_text_format_change = _without_user_formats(page_layout) == _without_user_formats(self._page_layout)
        self._page_layout = page_layout
        self._highlighter.set_page_layout(page_layout)
        if is_only_text_format_change:
            self._rehighlight_without_change()
            return
        self._gutter.set_page_layout(page_layout)
        self._apply_layout_to_all_lines()

    def get_page_layout(self) -> ScriptPageLayout:
        """The layout shown, with the episode's changes to it."""
        return self._page_layout

    def set_script_font(self, script_font: QFont) -> None:
        """Font of the whole script (layout spacing follows its line height)."""
        self.document().setDefaultFont(script_font)
        self._apply_layout_to_all_lines()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.PaletteChange:
            self._highlighter.set_palette(self.palette())
        super().changeEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        contents_rect = self.contentsRect()
        self._gutter.setGeometry(contents_rect.left(), contents_rect.top(), GUTTER_WIDTH, contents_rect.height())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Shift+Cmd-click (Shift+Ctrl-click) picks a whole Character line; Shift-click extends the text selection."""
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        clicked_block = self.cursorForPosition(event.position().toPoint()).block()
        clicked_element_index = _get_element_index(clicked_block) if clicked_block.text().strip() else -1
        if is_cue_pick_click(event):
            if read_line_state(clicked_block).element_type == ScriptElementType.CHARACTER and clicked_element_index >= 0:
                self.cue_pick_requested.emit(clicked_element_index)
            return
        if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.line_clicked.emit(clicked_element_index)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """In the read view, a click without a selection asks to edit there; a drag keeps its selection."""
        super().mouseReleaseEvent(event)
        is_plain_click = event.button() == Qt.MouseButton.LeftButton and not event.modifiers()
        if self.isReadOnly() and is_plain_click and not self.textCursor().hasSelection():
            self.edit_requested.emit()

    def _apply_layout_to_all_lines(self) -> None:
        self.setLineWrapColumnOrWidth(round(self._page_layout.text_width * self.logicalDpiX()) + GUTTER_WIDTH)
        was_modified = self.document().isModified()
        is_change_pending = self._change_timer.isActive()
        block = self.document().firstBlock()
        while block.isValid():
            QTextCursor(block).setBlockFormat(self._build_block_format(read_line_state(block)))
            block = block.next()
        # Indents are block formats: drop these steps from the undo history rather than undo a layout.
        self.document().clearUndoRedoStacks()
        self.document().setModified(was_modified)
        self._highlighter.rehighlight()
        if not is_change_pending:
            self._change_timer.stop()  # a new layout is not an edit (re-highlighting also signals a change)
        self._gutter.update()

    def _build_block_format(self, line_state: EditorLineState) -> QTextBlockFormat:
        """Indents and spacing of the layout for this line, plus its stored type."""
        element_format = get_element_page_format(self._page_layout, line_state.element_type, line_state.is_in_speech)
        dots_per_inch = self.logicalDpiX()
        line_height = QFontMetricsF(self.document().defaultFont()).lineSpacing()
        block_format = QTextBlockFormat()
        left_indent = element_format.left_indent
        if self._page_layout.uses_source_formatting:
            if line_state.is_centered:
                block_format.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            if line_state.is_indented:
                left_indent += _SOURCE_INDENT_INCHES
        block_format.setLeftMargin(left_indent * dots_per_inch)
        block_format.setRightMargin(element_format.right_indent * dots_per_inch)
        block_format.setTopMargin(element_format.space_above * line_height)
        write_line_state(block_format, line_state)
        return block_format

    # ----- Keys ---------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.has_picked_lines:
            self.picks_clear_requested.emit()  # the first Esc forgets the picked lines
            return
        if self.isReadOnly():
            super().keyPressEvent(event)  # moving and copying only
            return
        if self._completer.popup().isVisible() and event.key() in _COMPLETER_KEYS:
            event.ignore()  # the completion list handles them
            return
        has_no_modifier = not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in _RETURN_KEYS and has_no_modifier:
            self._insert_next_line()
        elif event.key() == Qt.Key.Key_Tab and has_no_modifier:
            self._cycle_type(step=1)
        elif event.key() == Qt.Key.Key_Backtab:
            self._cycle_type(step=-1)
        elif event.key() == Qt.Key.Key_Escape and has_no_modifier:
            self.read_requested.emit()  # an open completion list was closed by the first Esc (above)
        elif self._toggle_source_format_for_shortcut(event) or self._request_format_for_shortcut(event):
            return
        else:
            super().keyPressEvent(event)
            self._update_completion()

    def _insert_next_line(self) -> None:
        """Return: a split in the middle of a line, else a new line of the next type."""
        text_cursor = self.textCursor()
        if not text_cursor.atBlockEnd():
            text_cursor.insertBlock()  # both parts keep the line type
            self.setTextCursor(text_cursor)
            return
        line_state = read_line_state(text_cursor.block())
        next_type = get_type_after_return(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
        next_line_state = EditorLineState(next_type, get_origin_of_new_line(next_type))
        text_cursor.insertBlock(self._build_block_format(next_line_state), QTextCharFormat())
        self.setTextCursor(text_cursor)

    def _cycle_type(self, step: int) -> None:
        """Tab / Shift+Tab: the selected words, the selected lines, or the current line."""
        text_cursor = self.textCursor()
        if text_cursor.hasSelection() and self._is_selection_inside_a_dialog(text_cursor):
            self._cycle_inline_type(text_cursor, step)
        elif text_cursor.hasSelection():
            first_type = read_line_state(self.document().findBlock(text_cursor.selectionStart())).element_type
            self._retype_selected_lines(text_cursor, get_next_selection_type(first_type, step))
        else:
            line_state = read_line_state(text_cursor.block())
            next_type, is_next_in_speech = get_next_type_in_cycle(
                line_state.element_type, line_state.origin_type, line_state.is_in_speech, step
            )
            origin_type = get_origin_type(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
            next_line_state = keep_source_layout(EditorLineState(next_type, origin_type, is_next_in_speech), line_state)
            self._write_line_state(text_cursor.block(), next_line_state)
        self._on_cursor_moved()

    # ----- Type changes (also used by the toolbar and the context menu) -------

    def set_current_type(self, element_type: ScriptElementType) -> None:
        """Give this type to the selected words, the selected lines, or the current line."""
        text_cursor = self.textCursor()
        if text_cursor.hasSelection() and self._is_selection_inside_a_dialog(text_cursor):
            inline_type = element_type if element_type in DIRECTION_TYPES else None
            text_cursor.mergeCharFormat(build_inline_type_format(inline_type))
        else:
            self._retype_selected_lines(text_cursor, element_type)
        self._on_cursor_moved()

    def _cycle_inline_type(self, text_cursor: QTextCursor, step: int) -> None:
        start_cursor = QTextCursor(self.document())
        start_cursor.setPosition(text_cursor.selectionStart() + 1)
        next_inline_type = get_next_inline_type(read_inline_type(start_cursor.charFormat()), step)
        text_cursor.mergeCharFormat(build_inline_type_format(next_inline_type))

    def _retype_selected_lines(self, text_cursor: QTextCursor, element_type: ScriptElementType) -> None:
        """Retype each line touched by the cursor (or selection), in one undo step."""
        first_block = self.document().findBlock(text_cursor.selectionStart())
        last_block = self.document().findBlock(text_cursor.selectionEnd())
        text_cursor.beginEditBlock()
        block = first_block
        while block.isValid() and block.blockNumber() <= last_block.blockNumber():
            line_state = read_line_state(block)
            self._write_line_state(block, keep_source_layout(_retype_line_state(line_state, element_type), line_state))
            block = block.next()
        text_cursor.endEditBlock()

    def _write_line_state(self, block: QTextBlock, line_state: EditorLineState) -> None:
        QTextCursor(block).setBlockFormat(self._build_block_format(line_state))
        self._highlighter.rehighlightBlock(block)

    def _is_selection_inside_a_dialog(self, text_cursor: QTextCursor) -> bool:
        """Some words of one dialog line (not the whole line)."""
        block = self.document().findBlock(text_cursor.selectionStart())
        is_one_line = block == self.document().findBlock(text_cursor.selectionEnd())
        is_part_of_line = text_cursor.selectedText().strip() != block.text().strip()
        return is_one_line and is_part_of_line and read_line_state(block).element_type in _TYPES_WITH_INLINE_PARTS

    def _insert_text_with_inline_parts(self, insert_cursor: QTextCursor, script_element: ScriptElement) -> None:
        written_until = 0
        for inline_segment in script_element.inline_segments:
            insert_cursor.insertText(script_element.text[written_until : inline_segment.start], QTextCharFormat())
            insert_cursor.insertText(
                script_element.text[inline_segment.start : inline_segment.end],
                build_inline_type_format(inline_segment.element_type),
            )
            written_until = inline_segment.end
        insert_cursor.insertText(script_element.text[written_until:], QTextCharFormat())

    def _apply_runs(self, block: QTextBlock, script_element: ScriptElement) -> None:
        """Store the source formatting and the user's formatting of the element's words on the line just written."""
        run_cursor = QTextCursor(block)
        for text_run in script_element.runs:
            run_cursor.setPosition(block.position() + text_run.start)
            run_cursor.setPosition(block.position() + min(text_run.end, len(block.text())), QTextCursor.MoveMode.KeepAnchor)
            run_cursor.mergeCharFormat(build_source_run_format(text_run))
        for format_run in script_element.format_runs:
            run_cursor.setPosition(block.position() + format_run.start)
            run_cursor.setPosition(block.position() + min(format_run.end, len(block.text())), QTextCursor.MoveMode.KeepAnchor)
            run_cursor.mergeCharFormat(build_user_format(format_run.text_format))

    # ----- The user's formatting -----------------------------------------------

    def apply_user_format(self, text_format: TextFormat) -> None:
        """Give this format to the selected letters (one step of the undo history); the next typed letters without a selection."""
        text_cursor = self.textCursor()
        if text_cursor.hasSelection():
            text_cursor.mergeCharFormat(build_user_format(text_format))
        else:
            self.mergeCurrentCharFormat(build_user_format(text_format))

    def apply_user_format_to_element(self, element_index: int, text_format: TextFormat) -> None:
        """Give this format to a whole line (a cue formatted for this line only)."""
        element_blocks = self._list_element_blocks()
        if element_index < len(element_blocks):
            block = element_blocks[element_index]
            line_cursor = QTextCursor(block)
            line_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            line_cursor.mergeCharFormat(build_user_format(text_format))

    def set_element_format_runs(self, format_runs_by_element_index: dict[int, tuple[FormatRun, ...]]) -> None:
        """Replace the user's formatting of these lines (one step of the undo history)."""
        element_blocks = self._list_element_blocks()
        edit_cursor = QTextCursor(self.document())
        edit_cursor.beginEditBlock()
        for element_index, format_runs in format_runs_by_element_index.items():
            if element_index >= len(element_blocks):
                continue
            block = element_blocks[element_index]
            self._clear_user_format_between(edit_cursor, block.position(), block.position() + len(block.text()))
            for format_run in format_runs:
                edit_cursor.setPosition(block.position() + format_run.start)
                edit_cursor.setPosition(block.position() + min(format_run.end, len(block.text())), QTextCursor.MoveMode.KeepAnchor)
                edit_cursor.mergeCharFormat(build_user_format(format_run.text_format))
        edit_cursor.endEditBlock()

    def clear_user_format(self) -> None:
        """Remove the user's formatting from the selected letters (types and source formats stay)."""
        text_cursor = self.textCursor()
        if not text_cursor.hasSelection():
            return
        edit_cursor = QTextCursor(self.document())
        edit_cursor.beginEditBlock()
        self._clear_user_format_between(edit_cursor, text_cursor.selectionStart(), text_cursor.selectionEnd())
        edit_cursor.endEditBlock()

    def _clear_user_format_between(self, edit_cursor: QTextCursor, start_position: int, end_position: int) -> None:
        """Remove the user's formatting of the letters between these document positions (types and source formats stay)."""
        block = self.document().findBlock(start_position)
        while block.isValid() and block.position() <= end_position:
            fragment_iterator = block.begin()
            while not fragment_iterator.atEnd():
                fragment = fragment_iterator.fragment()
                start = max(fragment.position(), start_position)
                end = min(fragment.position() + fragment.length(), end_position)
                if start < end:
                    edit_cursor.setPosition(start)
                    edit_cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                    edit_cursor.setCharFormat(without_user_format(fragment.charFormat()))
                fragment_iterator += 1
            block = block.next()

    def get_selection_place(self) -> tuple[int, ScriptElementType, bool] | None:
        """(element index, line type, is the whole line selected) of a selection inside one line, else None."""
        text_cursor = self.textCursor()
        start_block = self.document().findBlock(text_cursor.selectionStart())
        if not text_cursor.hasSelection() or start_block != self.document().findBlock(text_cursor.selectionEnd()):
            return None
        selected_text = text_cursor.selectedText()
        is_whole_line = selected_text.strip() == start_block.text().strip()
        return _get_element_index(start_block), read_line_state(start_block).element_type, is_whole_line

    def get_shown_format_at_cursor(self) -> TextFormat:
        """How the letters at the cursor look (layout, rules and the user's formats together), for the toolbar."""
        text_cursor = self.textCursor()
        block = text_cursor.block()
        position_in_block = max(text_cursor.selectionStart() - block.position(), 0)
        shown_format = QTextCharFormat()
        for format_range in block.layout().formats():
            if format_range.start <= position_in_block < format_range.start + format_range.length:
                shown_format = QTextCharFormat(format_range.format)  # a copy: the list is temporary
        return read_shown_format(shown_format)

    def _request_format_for_shortcut(self, event: QKeyEvent) -> bool:
        """Cmd+B / I / U in a layout: ask the owner to switch the format (it decides where it goes). True if handled."""
        if self._page_layout.uses_source_formatting or not self.textCursor().hasSelection():
            return False
        shown_format = self.get_shown_format_at_cursor()
        for standard_key, attribute_name in _USER_FORMAT_SHORTCUTS:
            if event.matches(standard_key):
                self.text_format_requested.emit(TextFormat(**{attribute_name: not getattr(shown_format, attribute_name)}))
                return True
        return False

    def _toggle_source_format_for_shortcut(self, event: QKeyEvent) -> bool:
        """Ctrl+B / I / U in the original formatting: switch the format of the selection. True if handled."""
        if not self._page_layout.uses_source_formatting:
            return False
        for standard_key, property_id in _SOURCE_FORMAT_SHORTCUTS:
            if event.matches(standard_key):
                text_cursor = self.textCursor()
                is_set = bool(text_cursor.charFormat().property(property_id))
                toggled_format = QTextCharFormat()
                toggled_format.setProperty(property_id, not is_set)
                if text_cursor.hasSelection():
                    text_cursor.mergeCharFormat(toggled_format)
                else:
                    self.mergeCurrentCharFormat(toggled_format)  # for the next typed words
                self._highlighter.rehighlightBlock(text_cursor.block())
                return True
        return False

    # ----- Cursor, menu and completion ----------------------------------------

    def _on_cursor_moved(self) -> None:
        self.current_type_changed.emit(self.get_current_type())

    def _show_context_menu(self, menu_position: QPoint) -> None:
        """Standard edit menu, plus Change type for the words, lines or line under the cursor."""
        if not self.textCursor().hasSelection():
            self.setTextCursor(self.cursorForPosition(menu_position))
        context_menu = self.createStandardContextMenu(menu_position)
        context_menu.addSeparator()
        if not self.isReadOnly():  # the read view hides the line types
            context_menu.addMenu(build_change_type_menu(context_menu, self.palette(), self.get_current_type(), self.set_current_type))
        cursor_block = self.textCursor().block()
        if self._context_menu_extender is not None and cursor_block.text().strip():
            self._context_menu_extender(context_menu, _get_element_index(cursor_block), self.textCursor().positionInBlock())
        if self.isReadOnly() and self._read_only_menu_actions:
            context_menu.addSeparator()
            context_menu.addActions(self._read_only_menu_actions)
        context_menu.exec(self.viewport().mapToGlobal(menu_position))
        context_menu.deleteLater()

    def _build_completer(self) -> QCompleter:
        completer = QCompleter(self._character_names_model, self)
        completer.setWidget(self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.activated[str].connect(self._insert_completion)
        return completer

    def _update_completion(self) -> None:
        """In a Character line, propose the names starting like what is typed."""
        block = self.textCursor().block()
        typed_name = block.text().strip()
        known_names = {name.casefold() for name in self._character_names_model.stringList()}
        is_character_line = read_line_state(block).element_type == ScriptElementType.CHARACTER
        if not is_character_line or not typed_name or typed_name.casefold() in known_names:
            self._completer.popup().hide()
            return
        self._completer.setCompletionPrefix(typed_name)
        if self._completer.completionCount() == 0:
            self._completer.popup().hide()
            return
        popup_rect = self.cursorRect()
        popup_rect.setWidth(self._completer.popup().sizeHintForColumn(0) + 24)
        self._completer.complete(popup_rect)

    def _insert_completion(self, character_name: str) -> None:
        """The chosen name replaces the typed one, then Return goes on to the dialog."""
        text_cursor = self.textCursor()
        text_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        text_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        text_cursor.insertText(character_name)
        self.setTextCursor(text_cursor)
        self._insert_next_line()


def _retype_line_state(line_state: EditorLineState, element_type: ScriptElementType) -> EditorLineState:
    """New state of a line given another type: a direction stays in its speech, other types become the origin."""
    if element_type not in DIRECTION_TYPES:
        return EditorLineState(element_type, element_type, False)
    origin_type = get_origin_type(line_state.element_type, line_state.origin_type, line_state.is_in_speech)
    return EditorLineState(element_type, origin_type, origin_type == ScriptElementType.DIALOG)


def _build_line_state(script_element: ScriptElement) -> EditorLineState:
    """Line state of an element written in the editor (a direction has no origin type of its own)."""
    return EditorLineState(
        script_element.element_type,
        None if script_element.element_type in DIRECTION_TYPES else script_element.element_type,
        script_element.is_in_speech,
        script_element.is_centered,
        script_element.is_indented,
    )


def _build_element_from_block(block: QTextBlock) -> ScriptElement:
    line_state = read_line_state(block)
    inline_segments = ()
    if line_state.element_type in _TYPES_WITH_INLINE_PARTS:
        inline_segments = tuple(InlineSegment(start, end, inline_type) for start, end, inline_type in list_inline_ranges(block))
    is_in_speech = line_state.is_in_speech and line_state.element_type in DIRECTION_TYPES
    return ScriptElement(
        line_state.element_type,
        block.text(),
        is_in_speech,
        inline_segments,
        runs=list_source_runs(block),
        format_runs=list_format_runs(block),
        is_centered=line_state.is_centered,
        is_indented=line_state.is_indented,
    )


def _without_user_formats(page_layout: ScriptPageLayout) -> ScriptPageLayout:
    """The layout without the user's text, character and setup formats (what changes the lines' layout)."""
    return replace(page_layout, text_formats={}, character_formats={}, setup_formats={})


def _get_element_index(block: QTextBlock) -> int:
    """Index of a non-empty line among the elements of `get_elements` (empty lines are not elements)."""
    element_index = 0
    previous_block = block.previous()
    while previous_block.isValid():
        if previous_block.text().strip():
            element_index += 1
        previous_block = previous_block.previous()
    return element_index
