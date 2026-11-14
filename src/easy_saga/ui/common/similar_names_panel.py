"""Similar character names: ask the user whether it is a typo (same character) or two characters.

Used in an episode's Characters view and in the project's Characters tab. Each suggestion
is a row that takes the keyboard focus: Up / Down move between suggestions, Return answers
"Same character" (keeping the name chosen in the row), and the mouse works as usual.
After an answer, the focus goes to the next suggestion.
"""

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.core.script_analysis.character_identity import NameSimilarityVerdict, SimilarNamePair
from easy_saga.ui.common.keyboard_row import KeyboardAnswerRow, focus_row
from easy_saga.ui.common.layout_helpers import remove_all_widgets


class SimilarNamesPanel(QWidget):
    """One row per similar pair: names, hint, kept name, Same character / Different."""

    merge_requested = Signal(str, str)  # variant name, kept name
    pair_dismissed = Signal(str, str)  # the two names are different characters

    def __init__(self) -> None:
        super().__init__()
        self._similar_pairs: list[SimilarNamePair] = []
        self._pair_rows: list[KeyboardAnswerRow] = []
        # Row to focus once the answered pair is gone (the next suggestion takes its place).
        self._row_index_to_focus: int | None = None
        self._rows_layout = QVBoxLayout(self)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)

    def set_similar_pairs(self, similar_pairs: list[SimilarNamePair]) -> None:
        """Show these pairs (replacing the previous ones)."""
        self._similar_pairs = similar_pairs
        self._rebuild_rows()

    def pair_count(self) -> int:
        return len(self._similar_pairs)

    def get_similar_pairs(self) -> list[SimilarNamePair]:
        """The pairs shown, in order."""
        return self._similar_pairs

    def focus_first_pair(self) -> None:
        """Put the keyboard on the first suggestion (nothing when there is none)."""
        self._focus_row(0)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._rebuild_rows()
        super().changeEvent(event)

    def _rebuild_rows(self) -> None:
        remove_all_widgets(self._rows_layout)
        self._pair_rows = []
        if not self._similar_pairs:
            self._rows_layout.addWidget(QLabel(self.tr("Nothing to review")))
        for row_index, similar_pair in enumerate(self._similar_pairs):
            pair_row = self._build_pair_row(row_index, similar_pair)
            self._pair_rows.append(pair_row)
            self._rows_layout.addWidget(pair_row)
        if self._row_index_to_focus is not None:
            self._focus_row(min(self._row_index_to_focus, len(self._pair_rows) - 1))
            self._row_index_to_focus = None

    def _build_pair_row(self, row_index: int, similar_pair: SimilarNamePair) -> KeyboardAnswerRow:
        """Names with their line counts, the verdict and why, and the two answers."""
        names_label = QLabel(
            f"<b>{similar_pair.first_name}</b> ({similar_pair.first_line_count}) · "
            f"<b>{similar_pair.second_name}</b> ({similar_pair.second_line_count}) — "
            f"<i>{self._describe_verdict(similar_pair)}</i><br><small>{self._describe_reason(similar_pair)}</small>"
        )
        names_label.setWordWrap(True)
        kept_name_combo = QComboBox()
        kept_name_combo.addItems([similar_pair.first_name, similar_pair.second_name])
        same_character_button = QPushButton(self.tr("Same character"))
        same_character_button.setToolTip(self.tr("Return on a suggestion also answers Same character"))
        same_character_button.clicked.connect(
            lambda: self._request_merge(row_index, similar_pair, kept_name_combo.currentText())
        )
        different_button = QPushButton(self.tr("Different"))
        different_button.clicked.connect(lambda: self._dismiss_pair(row_index, similar_pair))

        # Kept name and answers on separate rows, so the buttons are never cut in a narrow column.
        kept_name_layout = QHBoxLayout()
        kept_name_layout.addWidget(QLabel(self.tr("Keep name:")))
        kept_name_layout.addWidget(kept_name_combo)
        kept_name_layout.addStretch()
        answers_layout = QHBoxLayout()
        answers_layout.addWidget(same_character_button)
        answers_layout.addWidget(different_button)
        answers_layout.addStretch()
        pair_row = KeyboardAnswerRow(
            on_move=lambda step: self._focus_row(row_index + step),
            on_return=same_character_button.click,
        )
        row_layout = QVBoxLayout(pair_row)
        row_layout.addWidget(names_label)
        row_layout.addLayout(kept_name_layout)
        row_layout.addLayout(answers_layout)
        return pair_row

    def _describe_verdict(self, similar_pair: SimilarNamePair) -> str:
        if similar_pair.verdict == NameSimilarityVerdict.KNOWN_ELSEWHERE:
            if similar_pair.known_from_episode:
                return self.tr("same character in {0}").format(similar_pair.known_from_episode)
            return self.tr("already the same character in the project")
        verdict_texts = {
            NameSimilarityVerdict.TYPO: self.tr("probably a typo"),
            NameSimilarityVerdict.UNSURE: self.tr("not sure"),
            NameSimilarityVerdict.TWO_CHARACTERS: self.tr("probably two characters"),
        }
        return verdict_texts[similar_pair.verdict]

    def _describe_reason(self, similar_pair: SimilarNamePair) -> str:
        """Why: where the other name comes from, and a character doesn't answer themselves."""
        if similar_pair.verdict == NameSimilarityVerdict.KNOWN_ELSEWHERE:
            return self.tr("Merged before: one click (or Return) does it here too.")
        if similar_pair.direct_reply_count:
            return self.tr("They reply to each other {0} times.").format(similar_pair.direct_reply_count)
        if similar_pair.known_from_episode:
            return self.tr("They never reply to each other (the rarer name speaks in {0}).").format(similar_pair.known_from_episode)
        return self.tr("They never reply to each other.")

    def _request_merge(self, row_index: int, similar_pair: SimilarNamePair, kept_name: str) -> None:
        """The name not kept becomes a variant of the kept one."""
        is_first_kept = kept_name == similar_pair.first_name
        variant_name = similar_pair.second_name if is_first_kept else similar_pair.first_name
        self._row_index_to_focus = row_index
        self.merge_requested.emit(variant_name, kept_name)

    def _dismiss_pair(self, row_index: int, similar_pair: SimilarNamePair) -> None:
        self._row_index_to_focus = row_index
        self.pair_dismissed.emit(similar_pair.first_name, similar_pair.second_name)

    def _focus_row(self, row_index: int) -> None:
        focus_row(self._pair_rows, row_index, self.isVisible())
