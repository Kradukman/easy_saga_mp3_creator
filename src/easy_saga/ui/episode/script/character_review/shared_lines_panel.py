"""Shared lines ("Joe + Lala"): choose the characters who all say the lines of a name."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QVBoxLayout, QWidget

from easy_saga.core.episode.script.character_suggestions import SharedLineCandidate
from easy_saga.ui.common.layout_helpers import remove_all_widgets
from easy_saga.ui.common.retranslation import follow_changes


class SharedLinesPanel(QWidget):
    """One block per name: select parts of the name, then Split or Not shared."""

    split_requested = Signal(str, tuple)  # shared name, part names
    shared_name_dismissed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._candidates: list[SharedLineCandidate] = []
        # Names added by the user with right-click > Split… (may have no separator in them).
        self._manual_candidates: list[SharedLineCandidate] = []
        self._rows_layout = QVBoxLayout(self)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        follow_changes(self, on_language_change=self._rebuild_rows)

    def set_candidates(self, candidates: list[SharedLineCandidate]) -> None:
        """Show these automatic candidates, plus the ones added by the user."""
        self._candidates = candidates
        self._rebuild_rows()

    def add_candidate(self, name: str) -> None:
        """Add a name to split by hand (right-click > Split… in the characters table)."""
        if name not in [candidate.name for candidate in self._all_candidates()]:
            self._manual_candidates.append(SharedLineCandidate(name, ()))
            self._rebuild_rows()

    def candidate_count(self) -> int:
        """The number of names that may share lines."""
        return len(self._all_candidates())

    def _all_candidates(self) -> list[SharedLineCandidate]:
        automatic_names = {candidate.name for candidate in self._candidates}
        return self._candidates + [
            candidate for candidate in self._manual_candidates if candidate.name not in automatic_names
        ]

    def _rebuild_rows(self) -> None:
        remove_all_widgets(self._rows_layout)
        all_candidates = self._all_candidates()
        if not all_candidates:
            self._rows_layout.addWidget(QLabel(self.tr("Nothing to review")))
        for candidate in all_candidates:
            self._rows_layout.addWidget(_SharedNameBlock(self, candidate))

    def forget_manual_candidate(self, name: str) -> None:
        """Forget a name the user added as sharing lines."""
        self._manual_candidates = [candidate for candidate in self._manual_candidates if candidate.name != name]


class _SharedNameBlock(QFrame):
    """Name field to select parts in, the chosen parts (removable), Split / Not shared."""

    def __init__(self, panel: SharedLinesPanel, candidate: SharedLineCandidate) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._panel = panel
        self._name = candidate.name
        self._part_names: list[str] = list(candidate.suggested_parts)
        self._name_field = QLineEdit(candidate.name)
        self._name_field.setReadOnly(True)
        self._name_field.setToolTip(self.tr("Select a name in this text, then add it as a character"))
        add_selection_button = QPushButton(self.tr("Add selection as character"))
        add_selection_button.clicked.connect(self._add_selected_part)
        self._parts_layout = QHBoxLayout()
        self._split_button = QPushButton(self.tr("Split"))
        self._split_button.clicked.connect(self._request_split)
        not_shared_button = QPushButton(self.tr("Not shared"))
        not_shared_button.clicked.connect(self._dismiss)

        answers_layout = QHBoxLayout()
        answers_layout.addWidget(self._split_button)
        answers_layout.addWidget(not_shared_button)
        answers_layout.addStretch()
        name_layout = QHBoxLayout()
        name_layout.addWidget(self._name_field, stretch=1)
        name_layout.addWidget(add_selection_button)
        block_layout = QVBoxLayout(self)
        block_layout.addLayout(name_layout)
        block_layout.addLayout(self._parts_layout)
        block_layout.addLayout(answers_layout)
        self._show_parts()

    def _show_parts(self) -> None:
        """One "Name ✕" button per chosen part; Split needs at least one part."""
        remove_all_widgets(self._parts_layout)
        self._parts_layout.addWidget(QLabel(self.tr("Characters:")))
        for part_name in self._part_names:
            part_button = QToolButton()
            part_button.setText(f"{part_name} ✕")
            part_button.setToolTip(self.tr("Remove"))
            part_button.clicked.connect(lambda _checked=False, name=part_name: self._remove_part(name))
            self._parts_layout.addWidget(part_button)
        self._parts_layout.addStretch()
        self._split_button.setEnabled(bool(self._part_names))

    def _add_selected_part(self) -> None:
        selected_name = self._name_field.selectedText().strip()
        if selected_name and selected_name not in self._part_names:
            self._part_names.append(selected_name)
            self._show_parts()

    def _remove_part(self, part_name: str) -> None:
        self._part_names.remove(part_name)
        self._show_parts()

    def _request_split(self) -> None:
        self._panel.forget_manual_candidate(self._name)
        self._panel.split_requested.emit(self._name, tuple(self._part_names))

    def _dismiss(self) -> None:
        self._panel.forget_manual_candidate(self._name)
        self._panel.shared_name_dismissed.emit(self._name)
