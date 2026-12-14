"""Shortcuts page of the settings: change, reset (each row's reset icon, or Reset all) or search the shortcut of every
action.

Click a shortcut cell (or select a row and press Return) and type the new keys. A shortcut
already used by another action is shown, and taken only if the user agrees.
"""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QKeySequenceEdit,
    QMessageBox,
    QPushButton,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.common.accessible_names import name_icon_button
from easy_saga.ui.common.fixed_shortcuts import find_fixed_shortcut_name
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField, filter_table_rows
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.ui.common.theme import spacing

# The reset icon beside the shortcut it resets; Default, text, last: the table stretches its last column.
_ACTION_COLUMN, _SHORTCUT_COLUMN, _RESET_COLUMN, _DEFAULT_COLUMN = range(4)
_RESET_COLUMN_WIDTH = 36  # the reset icon's button and its margins, in pixels


class ShortcutsPage(QWidget):
    """One row per action: name, shortcut (editable), reset icon, default."""

    def __init__(self, shortcut_registry: ShortcutRegistry) -> None:
        super().__init__()
        self._shortcut_registry = shortcut_registry
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._filter_rows)
        self.shortcuts_table = QTableWidget(0, 4)
        self.shortcuts_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.shortcuts_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.shortcuts_table.verticalHeader().hide()
        attach_table_behavior(self.shortcuts_table, width_caps={_RESET_COLUMN: _RESET_COLUMN_WIDTH})
        self.shortcuts_table.setSortingEnabled(False)  # the menus' order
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
            sequence_edit.setAccessibleName(
                self.tr("Shortcut of {0}").format(self._shortcut_registry.get_action_name(action_id))
            )
            sequence_edit.editingFinished.connect(
                lambda edit=sequence_edit, shown_id=action_id: self._on_sequence_edited(shown_id, edit)
            )
            self.shortcuts_table.setCellWidget(row, _SHORTCUT_COLUMN, sequence_edit)
            default_text = registered_shortcut.default_sequence.toString(QKeySequence.SequenceFormat.NativeText)
            self.shortcuts_table.setItem(row, _DEFAULT_COLUMN, QTableWidgetItem(default_text))
            reset_button = QToolButton()  # an icon: a word on every row took room and said the same thing
            reset_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
            reset_button.setAutoRaise(True)
            name_icon_button(reset_button, self.tr("Reset to the default shortcut"))
            reset_button.clicked.connect(lambda _checked=False, shown_id=action_id: self._reset(shown_id))
            self.shortcuts_table.setCellWidget(row, _RESET_COLUMN, reset_button)
        self._filter_rows(self.search_field.text())

    def _on_language_changed(self) -> None:
        self.retranslate()
        self.refresh_rows()  # the action names are translated

    def retranslate(self) -> None:
        self.shortcuts_table.setHorizontalHeaderLabels([self.tr("Action"), self.tr("Shortcut"), "", self.tr("Default")])
        self.search_field.setPlaceholderText(self.tr("Search an action…"))
        self.shortcuts_table.setAccessibleName(self.tr("Shortcuts"))
        self.reset_all_button.setText(self.tr("Reset all"))

    def _on_sequence_edited(self, action_id: str, sequence_edit: QKeySequenceEdit) -> None:
        """Take the new shortcut; if another action uses it, ask before moving it here."""
        sequence = sequence_edit.keySequence()
        if sequence == self._shortcut_registry.get_sequence(action_id):
            return
        fixed_name = find_fixed_shortcut_name(sequence)
        if fixed_name is not None:
            QMessageBox.information(
                self,
                self.tr("Shortcut already used"),
                self.tr("{0} is the shortcut of “{1}”, which cannot be changed. Choose other keys.").format(
                    sequence.toString(QKeySequence.SequenceFormat.NativeText), fixed_name
                ),
            )
            sequence_edit.setKeySequence(self._shortcut_registry.get_sequence(action_id))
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
        filter_table_rows(self.shortcuts_table, search_text, _ACTION_COLUMN)
