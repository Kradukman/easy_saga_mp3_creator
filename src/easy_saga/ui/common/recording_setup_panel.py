"""Setups to review: is "VO" (or "au téléphone") a recording setup of this character?

Used for the selected character in the Characters tab, and for every character of an
episode in its Characters view (each row then starts with the character's name).

One row per suggested marker, with its line count and an example line. Answers:
- Setup: the actor records these lines with their own setup (a new setup named after the marker);
- Add to: the marker is another way to write an existing setup ("V.O." for "VO");
- Not a setup: recorded like the normal voice; it stays staging information for the montage.
Up / Down move between suggestions, Return answers "Setup"; the mouse works as usual.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import SetupSuggestion
from easy_saga.ui.common.keyboard_row import KeyboardAnswerRow, focus_row
from easy_saga.ui.common.layout_helpers import remove_all_widgets


class RecordingSetupPanel(QWidget):
    """Suggested setups, one row per (character, marker), with their answers."""

    setup_created = Signal(str, str, str)  # character id, marker, setup name
    marker_added_to_setup = Signal(str, str, str)  # character id, marker, setup id
    marker_staged = Signal(str, str)  # character id, marker: not a setup

    def __init__(self) -> None:
        super().__init__()
        self._suggestions: list[tuple[ProjectCharacter, SetupSuggestion]] = []
        self._shows_character_names = False
        self._suggestion_rows: list[KeyboardAnswerRow] = []
        self._row_index_to_focus: int | None = None
        self._rows_layout = QVBoxLayout(self)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        follow_changes(self, on_language_change=self._rebuild_rows)

    def set_suggestions(
        self, suggestions: list[tuple[ProjectCharacter, SetupSuggestion]], shows_character_names: bool = False
    ) -> None:
        """Show these (character, suggestion) pairs; "Add to" offers each character's own setups."""
        if suggestions == self._suggestions and shows_character_names == self._shows_character_names:
            return  # same rows: keep the focus where it is
        self._suggestions = suggestions
        self._shows_character_names = shows_character_names
        self._rebuild_rows()

    def suggestion_count(self) -> int:
        """The number of recording setups suggested."""
        return len(self._suggestions)

    def focus_first_suggestion(self) -> None:
        """Give the focus to the first suggestion."""
        focus_row(self._suggestion_rows, 0, self.isVisible())

    def _rebuild_rows(self) -> None:
        remove_all_widgets(self._rows_layout)
        self._suggestion_rows = []
        if not self._suggestions:
            self._rows_layout.addWidget(QLabel(self.tr("Nothing to review")))
        for row_index, (character, suggestion) in enumerate(self._suggestions):
            suggestion_row = self._build_suggestion_row(row_index, character, suggestion)
            self._suggestion_rows.append(suggestion_row)
            self._rows_layout.addWidget(suggestion_row)
        if self._row_index_to_focus is not None:
            focus_row(
                self._suggestion_rows, min(self._row_index_to_focus, len(self._suggestion_rows) - 1), self.isVisible()
            )
            self._row_index_to_focus = None

    def _build_suggestion_row(
        self, row_index: int, character: ProjectCharacter, suggestion: SetupSuggestion
    ) -> KeyboardAnswerRow:
        """(Character,) marker, line count, example, then the answers."""
        marker_text = suggestion.shown_text
        if self._shows_character_names:
            marker_text = self.tr("{0} — {1}").format(character.name, suggestion.shown_text)
        marker_label = QLabel(
            self.tr("<b>{0}</b> — {1} lines<br><small>« {2} »</small>").format(
                marker_text, suggestion.line_count, suggestion.example_line
            )
        )
        marker_label.setWordWrap(True)
        setup_button = QPushButton(self.tr("Setup"))
        setup_button.setToolTip(self.tr("The actor records these lines with their own setup (Return)"))
        character_id = character.character_id
        setup_name = suggestion.shown_text.strip("() ,")
        setup_button.clicked.connect(
            lambda: self._answer(row_index, self.setup_created, character_id, suggestion.marker, setup_name)
        )
        staging_button = QPushButton(self.tr("Not a setup"))
        staging_button.setToolTip(
            self.tr("Recorded like the normal voice: it stays staging information for the montage")
        )
        staging_button.clicked.connect(
            lambda: self._answer(row_index, self.marker_staged, character_id, suggestion.marker)
        )
        answers_layout = QHBoxLayout()
        answers_layout.addWidget(setup_button)
        if character.recording_setups:
            answers_layout.addLayout(self._build_add_to_setup_layout(row_index, character, suggestion))
        answers_layout.addWidget(staging_button)
        answers_layout.addStretch()
        suggestion_row = KeyboardAnswerRow(
            on_move=lambda step: focus_row(self._suggestion_rows, row_index + step, self.isVisible()),
            on_return=setup_button.click,
        )
        row_layout = QVBoxLayout(suggestion_row)
        row_layout.addWidget(marker_label)
        row_layout.addLayout(answers_layout)
        return suggestion_row

    def _build_add_to_setup_layout(
        self, row_index: int, character: ProjectCharacter, suggestion: SetupSuggestion
    ) -> QHBoxLayout:
        """ "Add to [setup ▾]": the marker is another spelling of one of the character's setups."""
        setups_combo = QComboBox()
        for setup in character.recording_setups:
            setups_combo.addItem(setup.name, setup.setup_id)
        add_button = QPushButton(self.tr("Add to"))
        add_button.clicked.connect(
            lambda: self._answer(
                row_index,
                self.marker_added_to_setup,
                character.character_id,
                suggestion.marker,
                setups_combo.currentData(),
            )
        )
        add_layout = QHBoxLayout()
        add_layout.addWidget(add_button)
        add_layout.addWidget(setups_combo)
        return add_layout

    def _answer(self, row_index: int, answer_signal: Signal, *answer_arguments: str) -> None:
        """Send the answer; the next suggestion gets the focus once the list is rebuilt."""
        self._row_index_to_focus = row_index
        answer_signal.emit(*answer_arguments)
