"""WYSIWYG script editor: one typed element per line, Return / Tab to move between types.

- Return: Character -> Dialog, Dialog -> Character, a direction -> back to its origin type
  (see `core/episode/script/editing/element_type_navigation.py`); in the middle of a line, a split.
- Tab / Shift+Tab: cycles the type of the line (origin, Indication, Sound design, Music);
  with selected words in a dialog, cycles their type; with selected lines, their type.
- Character and Place lines propose the known names (`line_name_completer.py`).
- In the "original formatting" layout, Ctrl+B / Ctrl+I / Ctrl+U format the selected words.
- Copy / Cut / Paste keep the type of each line, also from one episode to another (`editor_clipboard.py`).
- Esc asks for the read view. In the read view (read-only, no type column) a click asks to edit there.
The page layout (indents, capitals…) comes from `core/episode/script/editing/page_layouts.py`; the document
helpers (elements ↔ blocks) are `editor_document.py`, the user's formatting `editor_user_formatting.py`.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from PySide6.QtCore import QMimeData, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QResizeEvent,
    QTextBlock,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QMenu, QTextEdit

from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.dialog_spelling import SpellingIssue
from easy_saga.core.episode.script.editing.dictation_commands import DictatedLine
from easy_saga.core.episode.script.editing.page_layouts import US_PODCAST_LAYOUT, ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.line_types import FIRST_LINE_TYPE, is_cue_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import FormatRun, TextFormat
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.text_view_selections import SelectionLayers
from easy_saga.ui.episode.script.change_type_menu import build_change_type_menu
from easy_saga.ui.episode.script.editor import editor_clipboard, editor_user_formatting
from easy_saga.ui.episode.script.editor.editor_block_properties import (
    EditorLineState,
    build_user_format,
    list_inline_ranges,
    read_inline_type,
    read_line_state,
)
from easy_saga.ui.episode.script.editor.editor_dictation import DictatedSentence
from easy_saga.ui.episode.script.editor.editor_document import (
    build_block_format,
    build_element_from_block,
    build_line_state,
    get_element_index,
    list_element_blocks,
    replace_element_texts,
    replace_text_ranges,
    without_user_formats,
    write_element,
    write_element_text,
)
from easy_saga.ui.episode.script.editor.editor_line_types import EditorLineTypes
from easy_saga.ui.episode.script.editor.element_type_gutter import GUTTER_WIDTH, ElementTypeGutter
from easy_saga.ui.episode.script.editor.line_name_completer import LineNameCompleter
from easy_saga.ui.episode.script.editor.script_editor_highlighter import ScriptEditorHighlighter
from easy_saga.ui.episode.script.editor.script_page_layouts import get_default_script_font
from easy_saga.ui.episode.script.script_highlighter import build_highlight_selections
from easy_saga.ui.episode.script.script_text_view import is_cue_pick_click

_CHANGE_DEBOUNCE_MILLISECONDS = 500
_MIN_WRAP_WIDTH = 120  # pixels: the text stays readable in a very narrow area
_RETURN_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
_COMPLETER_KEYS = (*_RETURN_KEYS, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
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
        self.gutter = ElementTypeGutter(self)
        self._change_timer = QTimer(self, singleShot=True, interval=_CHANGE_DEBOUNCE_MILLISECONDS)
        self._change_timer.timeout.connect(self.elements_changed)
        self.document().contentsChanged.connect(self._change_timer.start)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self.name_completer = LineNameCompleter(self)
        self.name_completer.name_chosen.connect(self._insert_completion)
        self._line_types = EditorLineTypes(self, self._build_block_format, self._highlighter.rehighlightBlock)
        self._context_menu_extender: ContextMenuExtender | None = None
        self._read_only_menu_actions: list[QAction] = []
        self._edit_menu_actions: list[QAction] = []
        self.has_picked_lines = False  # set by the owner, which keeps and draws the picked Character lines
        self._selection_layers = SelectionLayers(self)  # the character highlight (and picks), the find matches on top
        self.set_script_font(get_default_script_font())
        follow_changes(self, on_palette_change=lambda: self._highlighter.set_palette(self.palette()))

    # ----- Content ------------------------------------------------------------

    def set_elements(self, script_elements: list[ScriptElement]) -> None:
        """Show these elements (an empty script starts with a Scene line); clears undo history."""
        self.document().clear()
        insert_cursor = QTextCursor(self.document())
        for line_number, script_element in enumerate(script_elements or [ScriptElement(FIRST_LINE_TYPE, "")]):
            if line_number:
                insert_cursor.insertBlock()
            write_element(insert_cursor, script_element, self._build_block_format(build_line_state(script_element)))
        self._change_timer.stop()  # loading is not an edit
        self.document().clearUndoRedoStacks()
        self.document().setModified(False)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def replace_element_texts(self, new_text_by_element_index: dict[int, str]) -> None:
        """Replace the whole text of these elements (lines keep their type), in one step of the undo history."""
        replace_element_texts(self.document(), new_text_by_element_index)

    def replace_text_ranges(self, replacements: list[tuple[int, int, int, str]]) -> None:
        """Replace parts of lines (element index, start, end, new text), in one step of the undo history."""
        replace_text_ranges(self.document(), replacements)

    def set_spelling_check(self, find_issues: Callable[[str], list[SpellingIssue]] | None) -> None:
        """Underline the issues of the dialog lines (None: no spelling check)."""
        self._highlighter.set_spelling_check(find_issues)
        self._highlighter.rehighlight()

    def get_elements(self) -> list[ScriptElement]:
        """The typed lines of the editor (empty lines are left out)."""
        return [build_element_from_block(block) for block in self.list_element_blocks()]

    def list_element_blocks(self) -> list[QTextBlock]:
        """The non-empty blocks, in order: block n of this list is element n of `get_elements`."""
        return list_element_blocks(self.document())

    def get_element_text(self, element_index: int) -> str:
        """The text of an element ("" when there is no such element)."""
        element_blocks = self.list_element_blocks()
        return element_blocks[element_index].text() if 0 <= element_index < len(element_blocks) else ""

    def get_current_element_index(self) -> int:
        """The element (non-empty line) of the cursor."""
        return get_element_index(self.textCursor().block())

    def go_to_element(self, element_index: int) -> None:
        """Put the cursor at the start of the n-th non-empty line (an element of `get_elements`)."""
        element_blocks = self.list_element_blocks()
        if 0 <= element_index < len(element_blocks):
            self.setTextCursor(QTextCursor(element_blocks[element_index]))
            self.ensureCursorVisible()

    def get_type_at(self, block_number: int, position_in_block: int) -> ScriptElementType | None:
        """The type of the text at this place: its inline type (a sound in a dialog line), else its line's type."""
        block = self.document().findBlockByNumber(block_number)
        if not block.isValid():
            return None
        for start, end, inline_type in list_inline_ranges(block):
            if start <= position_in_block < end:
                return inline_type
        return read_line_state(block).element_type

    def get_current_type(self) -> ScriptElementType:
        """Type of the words at the cursor if typed, else of its line."""
        text_cursor = self.textCursor()
        return read_inline_type(text_cursor.charFormat()) or read_line_state(text_cursor.block()).element_type

    def has_pending_change(self) -> bool:
        """True when an edit waits to be analysed."""
        return self._change_timer.isActive()

    def flush_pending_change(self) -> None:
        """Emit `elements_changed` now if the user typed less than 0.5 s ago (before saving)."""
        if self._change_timer.isActive():
            self._change_timer.stop()
            self.elements_changed.emit()

    # ----- Clipboard (and drag and drop of text) --------------------------------

    def createMimeDataFromSelection(self) -> QMimeData:
        return editor_clipboard.build_selection_mime_data(self.document(), self.textCursor())

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        return editor_clipboard.has_elements(source) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source: QMimeData) -> None:
        """Paste copied script lines with their types; anything else as plain text."""
        pasted_elements = editor_clipboard.read_pasted_elements(source)
        if pasted_elements:
            self._insert_elements(pasted_elements)
        else:
            super().insertFromMimeData(source)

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
            write_element(insert_cursor, first_element, self._build_block_format(build_line_state(first_element)))
        else:
            write_element_text(insert_cursor, first_element)
        for script_element in script_elements[1:]:
            insert_cursor.insertBlock()
            insert_cursor.setCharFormat(QTextCharFormat())
            write_element(insert_cursor, script_element, self._build_block_format(build_line_state(script_element)))
        insert_cursor.endEditBlock()
        self.setTextCursor(insert_cursor)

    # ----- How it is shown ------------------------------------------------------

    def set_read_only_view(self, is_read_only: bool) -> None:
        """Read view: same formatting, no typing and no type column (the margin stays: no text jump)."""
        self.setReadOnly(is_read_only)
        self.gutter.setVisible(not is_read_only)
        if is_read_only:
            self.name_completer.hide()

    def set_read_only_menu_actions(self, actions: list[QAction]) -> None:
        """Actions added at the end of the context menu of the read view (e.g. Show original)."""
        self._read_only_menu_actions = actions

    def set_edit_menu_actions(self, actions: list[QAction]) -> None:
        """Actions added after Change type in the context menu while editing (e.g. Dictate this line); a hidden one is
        left out."""
        self._edit_menu_actions = actions

    def set_context_menu_extender(self, context_menu_extender: ContextMenuExtender) -> None:
        """Let the owner add actions about the element under the cursor to the context menu."""
        self._context_menu_extender = context_menu_extender

    def set_highlight_ranges(self, element_ranges: list[HighlightRange]) -> None:
        """Color these parts of the elements (the highlighted characters' names); `line_index` is the element index."""
        self._selection_layers.set_highlight_selections(self._build_element_selections(element_ranges))

    def set_playhead_ranges(self, element_ranges: list[HighlightRange]) -> None:
        """Color the elements under Reaper's playhead (between the character highlight and the find matches)."""
        self._selection_layers.set_playhead_selections(self._build_element_selections(element_ranges))

    def _build_element_selections(self, element_ranges: list[HighlightRange]) -> list[QTextEdit.ExtraSelection]:
        element_blocks = self.list_element_blocks()
        return build_highlight_selections(
            element_ranges,
            lambda index: element_blocks[index] if index < len(element_blocks) else QTextBlock(),
        )

    def set_find_selections(self, find_selections: list[QTextEdit.ExtraSelection]) -> None:
        """The matches of the find bar, drawn over the character highlight."""
        self._selection_layers.set_find_selections(find_selections)

    def set_name_formats(self, character_formats: dict[str, TextFormat], cue_formats: dict[str, TextFormat]) -> None:
        """Formats of characters' names in cue lines (by normalized name) and of whole cues (by normalized cue text)."""
        self._highlighter.set_name_formats(character_formats, cue_formats)
        self._rehighlight_without_change()

    def set_proposed_names(self, character_names: tuple[str, ...], place_names: tuple[str, ...]) -> None:
        """Names proposed while typing a Character line, and while typing a Place line."""
        self.name_completer.set_names(character_names, place_names)

    def set_page_layout(self, page_layout: ScriptPageLayout) -> None:
        """Lay out every line with this layout (the undo history is reset: indents are document formats).

        A layout that only changes the text formats of line types (the user's formatting) is just drawn
        again: no line is laid out again and the undo history stays.
        """
        is_only_text_format_change = without_user_formats(page_layout) == without_user_formats(self._page_layout)
        self._page_layout = page_layout
        self._highlighter.set_page_layout(page_layout)
        if is_only_text_format_change:
            self._rehighlight_without_change()
            return
        self.gutter.set_page_layout(page_layout)
        self._apply_layout_to_all_lines()

    def get_page_layout(self) -> ScriptPageLayout:
        """The layout shown, with the episode's changes to it."""
        return self._page_layout

    def set_script_font(self, script_font: QFont) -> None:
        """Font of the whole script (layout spacing follows its line height)."""
        self.document().setDefaultFont(script_font)
        self._apply_layout_to_all_lines()

    def _build_block_format(self, line_state: EditorLineState) -> QTextBlockFormat:
        return build_block_format(self._page_layout, line_state, self.document(), self.logicalDpiX())

    def _apply_layout_to_all_lines(self) -> None:
        fit_line_wrap(self, self._page_layout.text_width)
        with self._not_an_edit():
            block = self.document().firstBlock()
            while block.isValid():
                QTextCursor(block).setBlockFormat(self._build_block_format(read_line_state(block)))
                block = block.next()
            # Indents are block formats: drop these steps from the undo history rather than undo a layout.
            self.document().clearUndoRedoStacks()
            self._highlighter.rehighlight()
        self.gutter.update()

    def _rehighlight_without_change(self) -> None:
        with self._not_an_edit():
            self._highlighter.rehighlight()

    @contextmanager
    def _not_an_edit(self) -> Iterator[None]:
        """Laying out or drawing again signals document changes, which are not edits."""
        was_modified = self.document().isModified()
        is_change_pending = self._change_timer.isActive()
        yield
        self.document().setModified(was_modified)
        if not is_change_pending:
            self._change_timer.stop()

    # ----- Events ---------------------------------------------------------------

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        fit_line_wrap(self, self._page_layout.text_width)
        contents_rect = self.contentsRect()
        self.gutter.setGeometry(contents_rect.left(), contents_rect.top(), GUTTER_WIDTH, contents_rect.height())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Shift+Cmd-click (Shift+Ctrl-click) picks a whole Character line; Shift-click extends the text selection."""
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        clicked_block = self.cursorForPosition(event.position().toPoint()).block()
        clicked_element_index = get_element_index(clicked_block) if clicked_block.text().strip() else -1
        if is_cue_pick_click(event):
            if is_cue_type(read_line_state(clicked_block).element_type) and clicked_element_index >= 0:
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

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.has_picked_lines:
            self.picks_clear_requested.emit()  # the first Esc forgets the picked lines
            return
        if self.isReadOnly():
            super().keyPressEvent(event)  # moving and copying only
            return
        if self.name_completer.is_shown() and event.key() in _COMPLETER_KEYS:
            event.ignore()  # the completion list handles them
            return
        has_no_modifier = not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in _RETURN_KEYS and has_no_modifier:
            self._line_types.insert_next_line()
        elif event.key() == Qt.Key.Key_Tab and has_no_modifier:
            self._cycle_type(step=1)
        elif event.key() == Qt.Key.Key_Backtab:
            self._cycle_type(step=-1)
        elif event.key() == Qt.Key.Key_Escape and has_no_modifier:
            self.read_requested.emit()  # an open completion list was closed by the first Esc (above)
        elif self._handle_format_shortcut(event):
            return
        else:
            super().keyPressEvent(event)
            self._update_completion()

    # ----- Line types (the typing rules: `editor_line_types.py`) ---------------------

    def _cycle_type(self, step: int) -> None:
        self._line_types.cycle_type(step)
        self._on_cursor_moved()

    def set_current_type(self, element_type: ScriptElementType) -> None:
        """Give this type to the selected words, the selected lines, or the current line."""
        self._line_types.set_type(element_type)
        self._on_cursor_moved()

    def start_dictated_sentence(self, position: int | None = None) -> DictatedSentence:
        """A dictated sentence to be written at `position` (None: the cursor), then rewritten (`editor_dictation`)."""
        sentence_position = self.textCursor().position() if position is None else position
        return DictatedSentence(self, sentence_position, self._line_types.insert_dictated_lines)

    def write_dictated_sentence(self, dictated_sentence: DictatedSentence, dictated_lines: list[DictatedLine]) -> bool:
        """Write this version of a dictated sentence; False when the user changed it (it is theirs now)."""
        is_written = dictated_sentence.write(dictated_lines)
        if is_written:
            self.ensureCursorVisible()
            self._on_cursor_moved()
        return is_written

    # ----- The user's formatting -----------------------------------------------

    def apply_user_format(self, text_format: TextFormat) -> None:
        """Give this format to the selected letters (one undo step); without a selection, to the next typed letters."""
        text_cursor = self.textCursor()
        if text_cursor.hasSelection():
            text_cursor.mergeCharFormat(build_user_format(text_format))
        else:
            self.mergeCurrentCharFormat(build_user_format(text_format))

    def set_element_format_runs(self, format_runs_by_element_index: dict[int, tuple[FormatRun, ...]]) -> None:
        """Replace the user's formatting of these lines (one step of the undo history)."""
        editor_user_formatting.set_element_format_runs(self.document(), format_runs_by_element_index)

    def clear_user_format(self) -> None:
        """Remove the user's formatting from the selected letters (types and source formats stay)."""
        editor_user_formatting.clear_selection_user_format(self.textCursor())

    def get_selection_place(self) -> tuple[int, ScriptElementType, bool] | None:
        """(element index, line type, is the whole line selected) of a selection inside one line, else None."""
        return editor_user_formatting.get_selection_place(self.textCursor())

    def get_shown_format_at_cursor(self) -> TextFormat:
        """How the letters at the cursor look (layout, rules and the user's formats together), for the toolbar."""
        return editor_user_formatting.get_shown_format(self.textCursor())

    def _handle_format_shortcut(self, event: QKeyEvent) -> bool:
        """Cmd+B / I / U: the source format (original formatting), else ask the owner for the user's format."""
        text_cursor = self.textCursor()
        if self._page_layout.uses_source_formatting:
            toggled_format = editor_user_formatting.find_toggled_source_format(event, text_cursor.charFormat())
            if toggled_format is None:
                return False
            if text_cursor.hasSelection():
                text_cursor.mergeCharFormat(toggled_format)
            else:
                self.mergeCurrentCharFormat(toggled_format)  # for the next typed words
            self._highlighter.rehighlightBlock(text_cursor.block())
            return True
        if not text_cursor.hasSelection():
            return False
        requested_format = editor_user_formatting.find_requested_user_format(event, self.get_shown_format_at_cursor())
        if requested_format is not None:
            self.text_format_requested.emit(requested_format)
        return requested_format is not None

    # ----- Cursor, menu and completion ----------------------------------------

    def _on_cursor_moved(self) -> None:
        self.current_type_changed.emit(self.get_current_type())

    def _show_context_menu(self, menu_position: QPoint) -> None:
        """Standard edit menu, plus Change type for the words, lines or line under the cursor; the owner's actions are
        about the element under the mouse (`_place_cursor_for_menu`)."""
        mouse_cursor = _place_cursor_for_menu(self, menu_position)
        context_menu = self.createStandardContextMenu(menu_position)
        context_menu.addSeparator()
        if not self.isReadOnly():  # the read view hides the line types
            context_menu.addMenu(
                build_change_type_menu(context_menu, self.palette(), self.get_current_type(), self.set_current_type)
            )
            context_menu.addActions(self._edit_menu_actions)
        mouse_block = mouse_cursor.block()
        if self._context_menu_extender is not None and mouse_block.text().strip():
            self._context_menu_extender(context_menu, get_element_index(mouse_block), mouse_cursor.positionInBlock())
        if self.isReadOnly() and self._read_only_menu_actions:
            context_menu.addSeparator()
            context_menu.addActions(self._read_only_menu_actions)
        show_menu(context_menu, self.viewport().mapToGlobal(menu_position))

    def _update_completion(self) -> None:
        """In a Character or Place line, propose the names starting like what is typed."""
        block = self.textCursor().block()
        self.name_completer.propose_for(read_line_state(block).element_type, block.text())

    def _insert_completion(self, chosen_name: str) -> None:
        """The chosen name replaces the typed one, then Return goes on (to the dialog after a character)."""
        text_cursor = self.textCursor()
        text_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        text_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        text_cursor.insertText(chosen_name)
        self.setTextCursor(text_cursor)
        self._line_types.insert_next_line()


def fit_line_wrap(editor: QTextEdit, text_width_inches: float) -> None:
    """Lines as long as the layout's (as in the exports), or shorter when the editor is narrower: no side scroll.

    Laid out again only when the width changes (a long script takes time to wrap).
    """
    page_width = round(text_width_inches * editor.logicalDpiX()) + GUTTER_WIDTH
    wrap_width = max(min(page_width, editor.viewport().width()), _MIN_WRAP_WIDTH)
    if wrap_width != editor.lineWrapColumnOrWidth():
        editor.setLineWrapColumnOrWidth(wrap_width)


def _place_cursor_for_menu(script_editor: ScriptEditor, menu_position: QPoint) -> QTextCursor:
    """The place under the mouse; a right-click outside the selection moves the cursor there, as text editors do
    (inside it, the selection stays, for Copy and Change type)."""
    mouse_cursor = script_editor.cursorForPosition(menu_position)
    selection = script_editor.textCursor()
    is_in_selection = selection.selectionStart() <= mouse_cursor.position() <= selection.selectionEnd()
    if not selection.hasSelection() or not is_in_selection:
        script_editor.setTextCursor(mouse_cursor)
    return mouse_cursor
