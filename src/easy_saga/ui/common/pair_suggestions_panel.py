"""Pairs to review, one row each: are the two the same (merge, keeping one) or different? Names, voices…

Each suggestion is a row that takes the keyboard focus: Up / Down move between suggestions, Return answers
"Same" (keeping what is chosen in the row), and the mouse works as usual. After an answer, the focus goes to the
next suggestion. A subclass says what a pair is (`describe_pair`) and gives the texts, in its own translation
context (`get_texts`); the panel builds the rows and asks.
"""

from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.ui.common.keyboard_row import KeyboardAnswerRow, focus_row
from easy_saga.ui.common.layout_helpers import remove_all_widgets
from easy_saga.ui.common.retranslation import follow_changes


@dataclass(frozen=True)
class PairSuggestion:
    """One pair as the panel shows it.

    Attributes:
        first_key, second_key: What the answers carry (a name, a voice number).
        first_label, second_label: Their names in the Keep combo (the first one is proposed).
        description_html: The pair, the verdict and why (rich text).
    """

    first_key: object
    second_key: object
    first_label: str
    second_label: str
    description_html: str


@dataclass(frozen=True)
class PairTexts:
    """The panel's words: the Keep label, the two answers, and the empty list."""

    keep_label: str
    same_button: str
    same_button_tooltip: str
    different_button: str
    nothing_to_review: str


class PairSuggestionsPanel(QWidget):
    """One row per pair: description, kept one, Same / Different."""

    same_requested = Signal(object, object)  # (the key merged into the other, the key kept)
    different_requested = Signal(object, object)  # (first key, second key)

    def __init__(self) -> None:
        super().__init__()
        self._pairs: list[object] = []
        self._pair_rows: list[KeyboardAnswerRow] = []
        # Row to focus once the answered pair is gone (the next suggestion takes its place).
        self._row_index_to_focus: int | None = None
        self._rows_layout = QVBoxLayout(self)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        follow_changes(self, on_language_change=self._rebuild_rows)

    def describe_pair(self, pair: object) -> PairSuggestion:
        """How the subclass's pair is shown (built again on a language change)."""
        raise NotImplementedError

    def get_texts(self) -> PairTexts:
        """The panel's texts (title, buttons, hints): each subclass gives its own."""
        raise NotImplementedError

    def set_pairs(self, pairs: list) -> None:
        """Show these pairs (replacing the previous ones)."""
        self._pairs = list(pairs)
        self._rebuild_rows()

    def pair_count(self) -> int:
        """The number of pairs suggested."""
        return len(self._pairs)

    def focus_first_pair(self) -> None:
        """Put the keyboard on the first suggestion (nothing when there is none)."""
        self._focus_row(0)

    def _rebuild_rows(self) -> None:
        remove_all_widgets(self._rows_layout)
        self._pair_rows = []
        texts = self.get_texts()
        if not self._pairs:
            self._rows_layout.addWidget(QLabel(texts.nothing_to_review))
        for row_index, pair in enumerate(self._pairs):
            pair_row = self._build_pair_row(row_index, self.describe_pair(pair), texts)
            self._pair_rows.append(pair_row)
            self._rows_layout.addWidget(pair_row)
        if self._row_index_to_focus is not None:
            self._focus_row(min(self._row_index_to_focus, len(self._pair_rows) - 1))
            self._row_index_to_focus = None

    def _build_pair_row(self, row_index: int, suggestion: PairSuggestion, texts: PairTexts) -> KeyboardAnswerRow:
        """The description, the kept one, and the two answers."""
        description_label = QLabel(suggestion.description_html)
        description_label.setWordWrap(True)
        kept_combo = QComboBox()
        kept_combo.addItem(suggestion.first_label, suggestion.first_key)
        kept_combo.addItem(suggestion.second_label, suggestion.second_key)
        same_button = QPushButton(texts.same_button)
        same_button.setToolTip(texts.same_button_tooltip)
        same_button.clicked.connect(lambda: self._answer_same(row_index, suggestion, kept_combo.currentData()))
        different_button = QPushButton(texts.different_button)
        different_button.clicked.connect(lambda: self._answer_different(row_index, suggestion))

        # Kept one and answers on separate rows, so the buttons are never cut in a narrow column.
        kept_layout = QHBoxLayout()
        kept_layout.addWidget(QLabel(texts.keep_label))
        kept_layout.addWidget(kept_combo)
        kept_layout.addStretch()
        answers_layout = QHBoxLayout()
        answers_layout.addWidget(same_button)
        answers_layout.addWidget(different_button)
        answers_layout.addStretch()
        pair_row = KeyboardAnswerRow(
            on_move=lambda step: self._focus_row(row_index + step),
            on_return=same_button.click,
        )
        row_layout = QVBoxLayout(pair_row)
        row_layout.addWidget(description_label)
        row_layout.addLayout(kept_layout)
        row_layout.addLayout(answers_layout)
        return pair_row

    def _answer_same(self, row_index: int, suggestion: PairSuggestion, kept_key: object) -> None:
        """The one not kept is merged into the kept one."""
        merged_key = suggestion.second_key if kept_key == suggestion.first_key else suggestion.first_key
        self._row_index_to_focus = row_index
        self.same_requested.emit(merged_key, kept_key)

    def _answer_different(self, row_index: int, suggestion: PairSuggestion) -> None:
        self._row_index_to_focus = row_index
        self.different_requested.emit(suggestion.first_key, suggestion.second_key)

    def _focus_row(self, row_index: int) -> None:
        focus_row(self._pair_rows, row_index, self.isVisible())
