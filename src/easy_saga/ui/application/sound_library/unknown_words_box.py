"""Words to check, in Tools ▸ Sound analysis…: the words of the library's file names and of the open project's
sound-design lines that the glossary does not know (`core/.../unknown_words.py`), most frequent first.

Find words lists them; each gets a proposed English word from the local LLM when the AI analysis' models are
downloaded (Tools ▸ AI analysis…), found in the background and shown as it comes; the user corrects it, checks the
rows to keep, and Add checked to my glossary appends "word = english" lines to "Your glossary" (`words_added`).
A row without English is never added.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from easy_saga.core.application.sound_library.unknown_words import find_unknown_words
from easy_saga.ml.model_files import LABEL_MODEL, is_model_downloaded
from easy_saga.ml.word_translation import propose_english_words
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.sound_analysis_settings import get_user_glossary
from easy_saga.ui.common.ai_models import get_models_folder, get_shared_ai_models
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.ui.common.theme.style_state import set_text_role

# What the words come from: (texts, words to ignore such as the characters' names).
TextsGetter = Callable[[], tuple[list[str], frozenset[str]]]
_WORD_COLUMN, _ENGLISH_COLUMN, _COUNT_COLUMN = range(3)
_TABLE_HEIGHT = 160


class _ProposalSignals(QObject):
    """Made on the GUI thread: each proposal reaches the table there."""

    word_proposed = Signal(str, str)


class UnknownWordsBox(QGroupBox):
    """Words to check: the words of file names and sound lines the glossary does not know, with proposals."""

    words_added = Signal(list)  # list[tuple[str, str]]: (word, english) to add to the user's glossary

    def __init__(self) -> None:
        super().__init__()
        self._get_texts: TextsGetter = lambda: ([], frozenset())
        self._proposal_signals = _ProposalSignals(self)
        self._proposal_signals.word_proposed.connect(self._show_proposal)
        self._rows_by_word: dict[str, int] = {}
        self.explanation_label = build_hint_label()
        self.word_table = QTableWidget(0, 3)
        self.word_table.setFixedHeight(_TABLE_HEIGHT)
        self.word_table.verticalHeader().setVisible(False)
        attach_table_behavior(self.word_table)
        self.word_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.word_table.setSortingEnabled(False)  # most frequent first
        self.find_button = QPushButton()
        self.find_button.clicked.connect(self.find_words)
        self.add_button = QPushButton()
        self.add_button.clicked.connect(self.add_checked_words)
        self.status_label = QLabel()
        set_text_role(self.status_label, "muted")
        self._build_layout()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_texts_getter(self, get_texts: TextsGetter) -> None:
        """Give what reads the open project's sound lines and character names."""
        self._get_texts = get_texts

    def find_words(self) -> None:
        """List the unknown words; ask the local LLM for their English when it is downloaded."""
        texts, ignored_words = self._get_texts()
        unknown_words = find_unknown_words(texts, get_user_glossary(), ignored_words)
        self.word_table.setRowCount(0)
        self._rows_by_word = {}
        for word, count in unknown_words:
            self._add_row(word, count)
        self.add_button.setEnabled(bool(unknown_words))
        if not unknown_words:
            self.status_label.setText(self.tr("Every word of your file names and sound-design lines is known."))
        elif is_model_downloaded(LABEL_MODEL, get_models_folder()):
            self.status_label.setText(self.tr("Proposing English words…"))
            self._start_proposals([word for word, _count in unknown_words])
        else:
            self.status_label.setText(
                self.tr("Type the English of each word (Tools ▸ AI analysis… downloads a model that proposes it).")
            )

    def add_checked_words(self) -> None:
        """The checked rows with an English word go to "Your glossary"; they leave the table."""
        added_words = []
        for row in reversed(range(self.word_table.rowCount())):
            word_item, english_item = (
                self.word_table.item(row, _WORD_COLUMN),
                self.word_table.item(row, _ENGLISH_COLUMN),
            )
            english = english_item.text().strip()
            if word_item.checkState() == Qt.CheckState.Checked and english:
                added_words.insert(0, (word_item.text(), english))
                self.word_table.removeRow(row)
        self._rows_by_word = {
            self.word_table.item(row, _WORD_COLUMN).text(): row for row in range(self.word_table.rowCount())
        }
        if added_words:
            self.words_added.emit(added_words)
            self.status_label.setText(self.tr("{0} words added to your glossary.").format(len(added_words)))

    def retranslate(self) -> None:
        self.setTitle(self.tr("Words to check"))
        self.explanation_label.setText(
            self.tr(
                "The words of your file names and of your scripts' sound-design lines that the glossary does not "
                "know. Correct the English, check the rows to keep, add them to your glossary."
            )
        )
        self.word_table.setHorizontalHeaderLabels([self.tr("Word"), self.tr("English"), self.tr("Found")])
        self.find_button.setText(self.tr("Find words"))
        self.add_button.setText(self.tr("Add checked to my glossary"))

    def _add_row(self, word: str, count: int) -> None:
        row = self.word_table.rowCount()
        self.word_table.insertRow(row)
        word_item = QTableWidgetItem(word)
        word_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        word_item.setCheckState(Qt.CheckState.Unchecked)
        count_item = QTableWidgetItem(self.tr("{0}×").format(count))
        count_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.word_table.setItem(row, _WORD_COLUMN, word_item)
        self.word_table.setItem(row, _ENGLISH_COLUMN, QTableWidgetItem(""))
        self.word_table.setItem(row, _COUNT_COLUMN, count_item)
        self._rows_by_word[word] = row

    def _start_proposals(self, words: list[str]) -> None:
        answerer = get_shared_ai_models().label_reranker.model
        proposal_task = BackgroundTask(
            propose_english_words, words, answerer, self._proposal_signals.word_proposed.emit
        )
        proposal_task.signals.succeeded.connect(lambda _proposals: self.status_label.setText(""))
        proposal_task.signals.failed.connect(lambda _error: self.status_label.setText(""))
        proposal_task.start()

    def _show_proposal(self, word: str, english: str) -> None:
        """A proposal arrived: shown, and the row checked, unless the user already typed there."""
        row = self._rows_by_word.get(word)
        if row is None or not english:
            return
        english_item = self.word_table.item(row, _ENGLISH_COLUMN)
        if not english_item.text():
            english_item.setText(english)
            self.word_table.item(row, _WORD_COLUMN).setCheckState(Qt.CheckState.Checked)

    def _build_layout(self) -> None:
        button_row = QHBoxLayout()
        button_row.addWidget(self.find_button)
        button_row.addWidget(self.add_button)
        button_row.addWidget(self.status_label, stretch=1)
        self.add_button.setEnabled(False)
        box_layout = QVBoxLayout(self)
        box_layout.addWidget(self.explanation_label)
        box_layout.addWidget(self.word_table)
        box_layout.addLayout(button_row)
