"""The extra selections of a script text view, in layers: the character highlight, then the find matches on top."""

from PySide6.QtWidgets import QPlainTextEdit, QTextEdit


class SelectionLayers:
    """Keeps both layers of a text view and draws them in order."""

    def __init__(self, text_view: QTextEdit | QPlainTextEdit) -> None:
        self._text_view = text_view
        self._highlight_selections: list[QTextEdit.ExtraSelection] = []
        self._find_selections: list[QTextEdit.ExtraSelection] = []

    def set_highlight_selections(self, highlight_selections: list[QTextEdit.ExtraSelection]) -> None:
        self._highlight_selections = highlight_selections
        self._draw()

    def set_find_selections(self, find_selections: list[QTextEdit.ExtraSelection]) -> None:
        self._find_selections = find_selections
        self._draw()

    def _draw(self) -> None:
        self._text_view.setExtraSelections(self._highlight_selections + self._find_selections)
