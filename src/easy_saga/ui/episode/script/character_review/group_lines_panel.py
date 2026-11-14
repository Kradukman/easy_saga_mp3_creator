"""Group lines ("Tous", "Tout le monde"…): choose, line by line, which characters say them."""

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from easy_saga.core.script_analysis.character_identity import GroupLine
from easy_saga.ui.common.layout_helpers import remove_all_widgets

_CHECKBOX_COLUMN_COUNT = 3


class GroupLinesPanel(QWidget):
    """One row per group line: its text, a checkbox per character (suggestions checked), Apply."""

    line_speakers_chosen = Signal(list, tuple)  # cue line indexes, chosen speaker names

    def __init__(self) -> None:
        super().__init__()
        self._group_lines: list[GroupLine] = []
        self._character_names: tuple[str, ...] = ()
        self._rows_layout = QVBoxLayout(self)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)

    def set_group_lines(self, group_lines: list[GroupLine], character_names: tuple[str, ...]) -> None:
        """Show these group lines; `character_names` are the characters that can be chosen."""
        self._group_lines = group_lines
        self._character_names = character_names
        self._rebuild_rows()

    def line_count(self) -> int:
        return len(self._group_lines)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._rebuild_rows()
        super().changeEvent(event)

    def _rebuild_rows(self) -> None:
        remove_all_widgets(self._rows_layout)
        if not self._group_lines:
            self._rows_layout.addWidget(QLabel(self.tr("Nothing to review")))
        for group_line in self._group_lines:
            self._rows_layout.addWidget(self._build_group_line_row(group_line))

    def _build_group_line_row(self, group_line: GroupLine) -> QFrame:
        """Chapter, speaker and text; character checkboxes; Apply buttons."""
        chapter_prefix = f"[{group_line.chapter_title}] " if group_line.chapter_title else ""
        line_label = QLabel(f"{chapter_prefix}<b>{group_line.speaker_name}</b> — « {group_line.text} »")
        line_label.setWordWrap(True)
        speaker_checkboxes = self._build_speaker_checkboxes(group_line.suggested_speakers)
        checkboxes_layout = QGridLayout()
        for checkbox_index, speaker_checkbox in enumerate(speaker_checkboxes):
            checkboxes_layout.addWidget(
                speaker_checkbox, checkbox_index // _CHECKBOX_COLUMN_COUNT, checkbox_index % _CHECKBOX_COLUMN_COUNT
            )
        apply_button = QPushButton(self.tr("Apply"))
        apply_button.clicked.connect(
            lambda: self._choose_speakers([group_line.line_index], speaker_checkboxes)
        )
        answers_layout = QHBoxLayout()
        answers_layout.addWidget(apply_button)
        if group_line.chapter_title:
            apply_to_chapter_button = QPushButton(self.tr("Apply to all group lines of this chapter"))
            apply_to_chapter_button.clicked.connect(
                lambda: self._choose_speakers(self._get_chapter_line_indexes(group_line.chapter_title), speaker_checkboxes)
            )
            answers_layout.addWidget(apply_to_chapter_button)
        answers_layout.addStretch()

        group_line_row = QFrame()
        group_line_row.setFrameShape(QFrame.Shape.StyledPanel)
        row_layout = QVBoxLayout(group_line_row)
        row_layout.addWidget(line_label)
        row_layout.addLayout(checkboxes_layout)
        row_layout.addLayout(answers_layout)
        return group_line_row

    def _build_speaker_checkboxes(self, suggested_speakers: tuple[str, ...]) -> list[QCheckBox]:
        """One checkbox per character, the suggested ones (same scene) checked."""
        speaker_checkboxes = []
        for character_name in self._character_names:
            speaker_checkbox = QCheckBox(character_name)
            speaker_checkbox.setChecked(character_name in suggested_speakers)
            speaker_checkboxes.append(speaker_checkbox)
        return speaker_checkboxes

    def _get_chapter_line_indexes(self, chapter_title: str) -> list[int]:
        return [group_line.line_index for group_line in self._group_lines if group_line.chapter_title == chapter_title]

    def _choose_speakers(self, line_indexes: list[int], speaker_checkboxes: list[QCheckBox]) -> None:
        chosen_speakers = tuple(checkbox.text() for checkbox in speaker_checkboxes if checkbox.isChecked())
        if chosen_speakers:
            self.line_speakers_chosen.emit(line_indexes, chosen_speakers)
