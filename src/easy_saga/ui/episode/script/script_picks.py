"""Cue lines picked one by one with Shift+Cmd-click (Shift+Ctrl-click) in the script, to rename or re-assign them.

`ScriptPicks` holds the picked analysis lines, tells the script views there are picks (a plain click then
forgets them) and gives the picked cues to draw in the selection colors.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPalette

from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.script_line_lookup import ScriptLineLookup


class ScriptPicks(QObject):
    """The picked cue lines (analysis line indexes); `picks_changed` when they change."""

    picks_changed = Signal()

    def __init__(self, parent: QObject, get_line_lookup: Callable[[], ScriptLineLookup], script_views: tuple) -> None:
        super().__init__(parent)
        self._get_line_lookup = get_line_lookup
        self._script_views = script_views  # widgets with `has_picked_lines` (the editor, the original text)
        self._picked_line_indexes: set[int] = set()

    def list_line_indexes(self) -> list[int]:
        """The lines picked, in script order."""
        return sorted(self._picked_line_indexes)

    def toggle(self, line_index: int) -> None:
        """Pick or unpick one cue line (other lines are never picked)."""
        if self._get_line_lookup().is_cue_line(line_index):
            self._set_picked_lines(self._picked_line_indexes ^ {line_index})
            self.picks_changed.emit()

    def clear(self) -> None:
        """A plain click, Esc: no picks any more."""
        if self._picked_line_indexes:
            self._set_picked_lines(set())
            self.picks_changed.emit()

    def forget(self) -> None:
        """The lines may have moved (new analysis): no picks, without drawing again."""
        self._set_picked_lines(set())

    def list_highlight_ranges(self, palette: QPalette) -> list[HighlightRange]:
        """The cue of each picked line, in the selection colors."""
        selection_color = palette.highlight().color().name()
        selected_text_color = palette.highlightedText().color().name()
        line_lookup = self._get_line_lookup()
        picked_ranges = []
        for line_index in sorted(self._picked_line_indexes):
            classified_line = line_lookup.get_line(line_index)
            cue_segment = classified_line.cue_segment if classified_line is not None else None
            if cue_segment is not None:
                picked_ranges.append(
                    HighlightRange(line_index, cue_segment.start, cue_segment.end, selection_color, selected_text_color)
                )
        return picked_ranges

    def _set_picked_lines(self, picked_line_indexes: set[int]) -> None:
        self._picked_line_indexes = picked_line_indexes
        for script_view in self._script_views:
            script_view.has_picked_lines = bool(picked_line_indexes)
