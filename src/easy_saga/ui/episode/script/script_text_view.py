"""Read-only script text with a right-click menu to change the type of the selected text.

Right-click (Ctrl+click on macOS, handled by Qt; also Ctrl+click on Windows/Linux):
- with a selection: the selected text of each line is retyped;
- without a selection: the whole segment under the mouse is retyped.
A plain left click (not a drag selecting text) asks to edit the script at the clicked line; Esc asks
for the read view.
The view only emits requests; the Script tab applies them (with undo).
"""

import sys
from collections.abc import Callable

from PySide6.QtCore import QPoint, Qt, Signal, SignalInstance
from PySide6.QtGui import QAction, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QMenu, QPlainTextEdit, QTextEdit

from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.classified_script import ClassifiedLine, ClassifiedSegment
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.analysis.type_corrections import USER_CORRECTION_RULE_NAME, snap_range_to_text
from easy_saga.ui.episode.script.change_type_menu import build_change_type_menu
from easy_saga.ui.episode.script.script_highlighter import build_highlight_selections

# A line range is (line_index, start, end) in the line text.
LineRange = tuple[int, int, int]
# Called with the context menu, the line under the mouse and the position in that line.
ContextMenuExtender = Callable[[QMenu, int, int], None]


def emit_cue_pick_request(
    event: QMouseEvent, clicked_index: int, one_pick_signal: SignalInstance, range_pick_signal: SignalInstance
) -> None:
    """Shift+Cmd (Shift+Ctrl) picks or unpicks one cue line, Shift alone picks a range (Qt calls Cmd "Control" on macOS)."""
    is_one_line_pick = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
    (one_pick_signal if is_one_line_pick else range_pick_signal).emit(clicked_index)


class ScriptTextView(QPlainTextEdit):
    """The colored script; its context menu requests type changes for line ranges."""

    type_change_requested = Signal(list, object)  # list[LineRange], ScriptElementType
    type_reset_requested = Signal(list)  # list[LineRange]
    edit_requested = Signal(int)  # line clicked: edit the script there
    read_requested = Signal()  # Esc: back to the read view
    cue_pick_requested = Signal(int)  # Shift+Cmd/Ctrl-click on a cue line: line index to pick or unpick
    cue_range_pick_requested = Signal(int)  # Shift-click on a cue line: pick up to this line index
    line_clicked = Signal(int)  # plain click: line index, the start of a Shift-click range
    picks_clear_requested = Signal()  # Esc while lines are picked

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._classified_lines: tuple[ClassifiedLine, ...] = ()
        self._extra_menu_actions: list[QAction] = []
        self._context_menu_extender: ContextMenuExtender | None = None
        self.has_picked_lines = False  # set by the owner, which keeps and draws the picked cue lines
        # Extra selections: the character highlight (and picks), then the matches of the find bar on top.
        self._highlight_selections: list[QTextEdit.ExtraSelection] = []
        self._find_selections: list[QTextEdit.ExtraSelection] = []

    def set_classified_lines(self, classified_lines: tuple[ClassifiedLine, ...]) -> None:
        """Segments currently displayed (used to find the segment under the mouse)."""
        self._classified_lines = classified_lines

    def set_highlight_ranges(self, highlight_ranges: list[HighlightRange]) -> None:
        """Color these parts of the lines (the highlighted characters' names); block n is line n."""
        self._highlight_selections = build_highlight_selections(highlight_ranges, self.document().findBlockByNumber)
        self.setExtraSelections(self._highlight_selections + self._find_selections)

    def set_find_selections(self, find_selections: list[QTextEdit.ExtraSelection]) -> None:
        """The matches of the find bar, drawn over the character highlight."""
        self._find_selections = find_selections
        self.setExtraSelections(self._highlight_selections + self._find_selections)

    def get_type_at(self, line_index: int, position_in_line: int) -> ScriptElementType | None:
        """The type of the text at this place (None outside any typed segment)."""
        return self._get_type_at(line_index, position_in_line)

    def add_context_menu_actions(self, actions: list[QAction]) -> None:
        """Extra actions shown at the end of the context menu (e.g. Undo / Redo)."""
        self._extra_menu_actions.extend(actions)

    def set_context_menu_extender(self, context_menu_extender: ContextMenuExtender) -> None:
        """Let the owner add actions about the line under the mouse to the context menu."""
        self._context_menu_extender = context_menu_extender

    def get_target_line_ranges(self, menu_position: QPoint) -> list[LineRange]:
        """Ranges a type change applies to: the selection, else the segment under the mouse."""
        if self.textCursor().hasSelection():
            return self._get_selected_line_ranges()
        segment_range = self._get_segment_range_at(menu_position)
        return [segment_range] if segment_range else []

    def mousePressEvent(self, event: QMouseEvent) -> None:
        clicked_line_index = self.cursorForPosition(event.position().toPoint()).blockNumber()
        if event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            # Shift-click picks cue lines (a range; one with Cmd or Ctrl too), and never selects text.
            if self._has_character_cue(clicked_line_index):
                emit_cue_pick_request(event, clicked_line_index, self.cue_pick_requested, self.cue_range_pick_requested)
            return
        if event.button() == Qt.MouseButton.LeftButton and not event.modifiers():
            self.line_clicked.emit(clicked_line_index)
        # macOS already turns Ctrl+click into a right-click; do the same on Windows/Linux.
        is_control_click = (
            sys.platform != "darwin"
            and event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        )
        if is_control_click:
            self._show_context_menu(event.position().toPoint())
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.has_picked_lines:
            self.picks_clear_requested.emit()  # the first Esc forgets the picked lines
            return
        if event.key() == Qt.Key.Key_Escape and not event.modifiers():
            self.read_requested.emit()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """A click without a selection switches to the editor; a drag keeps its selection."""
        super().mouseReleaseEvent(event)
        is_plain_click = event.button() == Qt.MouseButton.LeftButton and not event.modifiers()
        if is_plain_click and not self.textCursor().hasSelection():
            self.edit_requested.emit(self.cursorForPosition(event.position().toPoint()).blockNumber())

    def _show_context_menu(self, menu_position: QPoint) -> None:
        """Standard Copy/Select all menu, plus Change type, Reset and the extra actions."""
        context_menu = self.createStandardContextMenu(menu_position)
        target_line_ranges = self.get_target_line_ranges(menu_position)
        if target_line_ranges:
            context_menu.addSeparator()
            context_menu.addMenu(
                build_change_type_menu(
                    context_menu,
                    self.palette(),
                    self._get_type_at(*target_line_ranges[0][:2]),
                    lambda chosen_type: self.type_change_requested.emit(target_line_ranges, chosen_type),
                )
            )
            if self._touches_user_correction(target_line_ranges):
                reset_action = context_menu.addAction(self.tr("Reset to automatic type"))
                reset_action.triggered.connect(lambda: self.type_reset_requested.emit(target_line_ranges))
        if self._context_menu_extender is not None:
            mouse_cursor = self.cursorForPosition(menu_position)
            self._context_menu_extender(context_menu, mouse_cursor.blockNumber(), mouse_cursor.positionInBlock())
        if self._extra_menu_actions:
            context_menu.addSeparator()
            context_menu.addActions(self._extra_menu_actions)
        context_menu.exec(self.viewport().mapToGlobal(menu_position))
        context_menu.deleteLater()

    def _get_selected_line_ranges(self) -> list[LineRange]:
        """Split the selection into one trimmed range per line."""
        text_cursor = self.textCursor()
        document = self.document()
        first_block = document.findBlock(text_cursor.selectionStart())
        last_block = document.findBlock(text_cursor.selectionEnd())
        line_ranges = []
        block = first_block
        while block.isValid() and block.blockNumber() <= last_block.blockNumber():
            start = text_cursor.selectionStart() - block.position() if block == first_block else 0
            end = text_cursor.selectionEnd() - block.position() if block == last_block else len(block.text())
            snapped_range = snap_range_to_text(block.text(), max(start, 0), min(end, len(block.text())))
            if snapped_range:
                line_ranges.append((block.blockNumber(), *snapped_range))
            block = block.next()
        return line_ranges

    def _get_segment_range_at(self, menu_position: QPoint) -> LineRange | None:
        """Range of the segment under the mouse, or None over blank or unclassified text."""
        mouse_cursor = self.cursorForPosition(menu_position)
        segment = self._find_segment(mouse_cursor.blockNumber(), mouse_cursor.positionInBlock())
        if segment is None:
            return None
        return mouse_cursor.blockNumber(), segment.start, segment.end

    def _get_type_at(self, line_index: int, position_in_line: int) -> ScriptElementType | None:
        segment = self._find_segment(line_index, position_in_line)
        return segment.element_type if segment else None

    def _has_character_cue(self, line_index: int) -> bool:
        if line_index >= len(self._classified_lines):
            return False
        segments = self._classified_lines[line_index].segments
        return any(segment.element_type == ScriptElementType.CHARACTER for segment in segments)

    def _find_segment(self, line_index: int, position_in_line: int) -> ClassifiedSegment | None:
        """Segment containing this position of the line (the end of a segment counts too)."""
        if not 0 <= line_index < len(self._classified_lines):
            return None
        for segment in self._classified_lines[line_index].segments:
            if segment.start <= position_in_line <= segment.end:
                return segment
        return None

    def _touches_user_correction(self, line_ranges: list[LineRange]) -> bool:
        """True if one of the ranges overlaps a segment typed by the user."""
        for line_index, start, end in line_ranges:
            if line_index >= len(self._classified_lines):
                continue
            for segment in self._classified_lines[line_index].segments:
                if segment.rule_name == USER_CORRECTION_RULE_NAME and segment.start < end and start < segment.end:
                    return True
        return False

