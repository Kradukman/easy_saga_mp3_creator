"""Shortcuts page of the settings: change, reset or search the shortcut of every action.

Click a shortcut cell (or select a row and press Return) and type the new keys. A shortcut
already used by another action is shown, and taken only if the user agrees.
"""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.application.shortcuts import ShortcutRegistry

_ACTION_COLUMN, _SHORTCUT_COLUMN, _DEFAULT_COLUMN, _RESET_COLUMN = range(4)


class ShortcutsPage(QWidget):
    """One row per action: name, shortcut (editable), default, reset."""

    def __init__(self, shortcut_registry: ShortcutRegistry) -> None:
        super().__init__()
        self._shortcut_registry = shortcut_registry
        self.search_field = QLineEdit()
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self._filter_rows)
        self.shortcuts_table = QTableWidget(0, 4)
        self.shortcuts_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.shortcuts_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.shortcuts_table.verticalHeader().hide()
        self.shortcuts_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.shortcuts_table.horizontalHeader().setSectionResizeMode(_ACTION_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.reset_all_button = QPushButton()
        self.reset_all_button.clicked.connect(self._reset_all)
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.reset_all_button)
        page_layout = QVBoxLayout(self)
        spacing.apply_page_margins(page_layout)
        page_layout.addWidget(self.search_field)
        page_layout.addWidget(self.shortcuts_table, stretch=1)
        page_layout.addLayout(buttons_layout)
        self.retranslate()
        self.refresh_rows()
        follow_changes(self, on_language_change=self._on_language_changed)

    def refresh_rows(self) -> None:
        """One row per registered action, with its current shortcut in an editor."""
        registered_shortcuts = self._shortcut_registry.list_shortcuts()
        self.shortcuts_table.setRowCount(0)  # drops the editors of the previous rows (no leftovers on screen)
        self.shortcuts_table.setRowCount(len(registered_shortcuts))
        for row, registered_shortcut in enumerate(registered_shortcuts):
            action_id = registered_shortcut.action_id
            self.shortcuts_table.setItem(
                row, _ACTION_COLUMN, QTableWidgetItem(self._shortcut_registry.get_action_name(action_id))
            )
            sequence_edit = QKeySequenceEdit(self._shortcut_registry.get_sequence(action_id))
            sequence_edit.setMaximumSequenceLength(1)
            sequence_edit.setClearButtonEnabled(True)
            sequence_edit.editingFinished.connect(
                lambda edit=sequence_edit, shown_id=action_id: self._on_sequence_edited(shown_id, edit)
            )
            self.shortcuts_table.setCellWidget(row, _SHORTCUT_COLUMN, sequence_edit)
            default_text = registered_shortcut.default_sequence.toString(QKeySequence.SequenceFormat.NativeText)
            self.shortcuts_table.setItem(row, _DEFAULT_COLUMN, QTableWidgetItem(default_text))
            reset_button = QPushButton(self.tr("Reset"))
            reset_button.clicked.connect(lambda _checked, shown_id=action_id: self._reset(shown_id))
            self.shortcuts_table.setCellWidget(row, _RESET_COLUMN, reset_button)
        self._filter_rows(self.search_field.text())

    def _on_language_changed(self) -> None:
        self.retranslate()
        self.refresh_rows()  # the action names are translated

    def retranslate(self) -> None:
        self.shortcuts_table.setHorizontalHeaderLabels([self.tr("Action"), self.tr("Shortcut"), self.tr("Default"), ""])
        self.search_field.setPlaceholderText(self.tr("Search an action…"))
        self.reset_all_button.setText(self.tr("Reset all"))

    def _on_sequence_edited(self, action_id: str, sequence_edit: QKeySequenceEdit) -> None:
        """Take the new shortcut; if another action uses it, ask before moving it here."""
        sequence = sequence_edit.keySequence()
        if sequence == self._shortcut_registry.get_sequence(action_id):
            return
        conflicting_ids = self._shortcut_registry.find_conflicts(sequence, ignored_action_id=action_id)
        if conflicting_ids and not self._confirm_takeover(sequence, conflicting_ids):
            sequence_edit.setKeySequence(self._shortcut_registry.get_sequence(action_id))
            return
        for conflicting_id in conflicting_ids:
            self._shortcut_registry.set_shortcut(conflicting_id, QKeySequence())
        self._shortcut_registry.set_shortcut(action_id, sequence)
        if conflicting_ids:
            self.refresh_rows()

    def _confirm_takeover(self, sequence: QKeySequence, conflicting_ids: list[str]) -> bool:
        conflicting_names = ", ".join(
            self._shortcut_registry.get_action_name(action_id) for action_id in conflicting_ids
        )
        answer = QMessageBox.question(
            self,
            self.tr("Shortcut already used"),
            self.tr("{0} is already the shortcut of “{1}”. Use it here instead?").format(
                sequence.toString(QKeySequence.SequenceFormat.NativeText), conflicting_names
            ),
        )
        return answer == QMessageBox.StandardButton.Yes

    def _reset(self, action_id: str) -> None:
        self._shortcut_registry.reset(action_id)
        self.refresh_rows()

    def _reset_all(self) -> None:
        self._shortcut_registry.reset_all()
        self.refresh_rows()

    def _filter_rows(self, search_text: str) -> None:
        searched_text = search_text.casefold()
        for row in range(self.shortcuts_table.rowCount()):
            action_name = self.shortcuts_table.item(row, _ACTION_COLUMN).text().casefold()
            self.shortcuts_table.setRowHidden(row, searched_text not in action_name)
