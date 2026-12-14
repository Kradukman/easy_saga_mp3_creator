"""Language ▸ Edit translations…: every text of the app, where it is shown, its English original and its French
translation; the user rewrites either in place.

- the table (the app's table, always wrapped): Description, Location (the code's file:line in its tooltip), English
  (original) and French; a double-click or F2 types a text over several lines (Enter: a new line; Tab, a click
  elsewhere or Cmd/Ctrl+Enter: done; Esc: cancel). A rewritten text is in italics.
- a rewritten text is saved at once in the app's data folder and shown at once in the whole app
  (`LanguageManager.apply_overrides`); typing the original again, or emptying the cell, gives it back;
- a text with a placeholder ("{0}") the original lacks is refused (the app could not show it);
- right-click a row: back to the original English, French, or both; search any column; "Only my changes".
The texts are read from the Qt Linguist source (`easy_saga_fr.ts`, shipped with the app) when the window first shows.
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QMenu, QVBoxLayout, QWidget

from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.i18n import TRANSLATION_SOURCE_PATH, LanguageManager
from easy_saga.i18n.translation_catalog import TranslationEntry, is_translation_safe, read_ts_entries
from easy_saga.ui.application.translation_places import describe_code_places, describe_place, describe_text
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.common.theme import spacing

# Its first size, in characters and lines of the app's font (a wide table to read; the user may resize it).
_WIDTH_IN_CHARACTERS = 160
_HEIGHT_IN_LINES = 45
_TEXT_LANGUAGES = (ENGLISH, FRENCH)


@dataclass(frozen=True)
class _TextRow:
    """A text of the app and what the user rewrote of it, per language (a missing language: not rewritten)."""

    entry: TranslationEntry
    users_texts: tuple[tuple[str, str], ...] = ()  # (language, text)

    def get_users_text(self, language: str) -> str | None:
        """The user's text in that language, or None."""
        return dict(self.users_texts).get(language)

    def get_original(self, language: str) -> str:
        """The app's text in that language: the English source, or its French translation."""
        return self.entry.source if language == ENGLISH else self.entry.translation

    def get_shown_text(self, language: str) -> str:
        """What the app shows in that language."""
        users_text = self.get_users_text(language)
        return users_text if users_text is not None else self.get_original(language)


class TranslationEditorDialog(QDialog):
    """The texts of the app, searchable, each rewritable in English and in French."""

    def __init__(self, languages: LanguageManager, parent: QWidget | None = None) -> None:
        """`languages`: the app's translators; it keeps the user's texts and shows them at once."""
        super().__init__(parent)
        self._languages = languages
        self._is_filled = False
        self.hint_label = build_hint_label()
        self.search_field = SearchField()
        self.search_field.textChanged.connect(lambda text: self.text_table.set_search_text(text))
        self.changes_only_box = QCheckBox()
        self.changes_only_box.toggled.connect(self._on_changes_only_toggled)
        self.text_table = DataTable(self._build_columns(), lambda row: row.entry.key, is_always_wrapped=True)
        self.text_table.add_row_actions = self._add_row_actions
        self.status_label = build_hint_label()
        self.close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)  # as every dialog
        self.close_buttons.rejected.connect(self.close)
        self._lay_out()
        self.resize(
            self.fontMetrics().averageCharWidth() * _WIDTH_IN_CHARACTERS, self.fontMetrics().height() * _HEIGHT_IN_LINES
        )
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Edit translations"))
        self.hint_label.setText(
            self.tr(
                "Double-click or F2 to rewrite a text in English or in French: Enter starts a new line, Tab or a "
                "click elsewhere saves it. The whole app shows it at once. Right-click a row to go back to the "
                "original."
            )
        )
        self.search_field.setPlaceholderText(self.tr("Search a text or a place…"))
        self.changes_only_box.setText(self.tr("Only my changes"))
        self.text_table.setAccessibleName(self.tr("Texts of the app"))

    def showEvent(self, event: QShowEvent) -> None:
        """The texts are read the first time the window shows (not at the app's start)."""
        if not self._is_filled:
            self._is_filled = True
            self.text_table.set_rows([self._build_row(entry) for entry in read_ts_entries(TRANSLATION_SOURCE_PATH)])
        super().showEvent(event)

    def _build_columns(self) -> list[TableColumn]:
        return [
            TableColumn(lambda: self.tr("Description"), lambda row: describe_text(row.entry)),
            TableColumn(
                lambda: self.tr("Location"),
                lambda row: describe_place(row.entry),
                tooltip=lambda row: describe_code_places(row.entry),
            ),
            self._build_text_column(ENGLISH, lambda: self.tr("English (original)")),
            self._build_text_column(FRENCH, lambda: self.tr("French")),
        ]

    def _build_text_column(self, language: str, title: Callable[[], str]) -> TableColumn:
        """A language's texts, rewritten in place over several lines; the user's in italics."""
        return TableColumn(
            title,
            lambda row: row.get_shown_text(language),
            tooltip=lambda row: self._describe_change(row, language),
            is_italic=lambda row: row.get_users_text(language) is not None,
            edit_text=lambda row, text: self._on_text_typed(row, language, text),
            is_wrappable=True,
            is_multiline=True,
        )

    def _lay_out(self) -> None:
        filter_row = QHBoxLayout()
        filter_row.addWidget(self.search_field, stretch=1)
        filter_row.addWidget(self.changes_only_box)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.hint_label)
        dialog_layout.addLayout(filter_row)
        dialog_layout.addWidget(self.text_table, stretch=1)
        dialog_layout.addWidget(self.status_label)
        dialog_layout.addWidget(self.close_buttons)

    def _build_row(self, entry: TranslationEntry) -> _TextRow:
        users_texts = tuple(
            (language, users_text)
            for language in _TEXT_LANGUAGES
            if (users_text := self._languages.overrides.get_text(language, entry.key)) is not None
        )
        return _TextRow(entry, users_texts)

    def _describe_change(self, row: _TextRow, language: str) -> str:
        if row.get_users_text(language) is None:
            return ""
        return self.tr("Changed by you. Original: {0}").format(row.get_original(language))

    def _add_row_actions(self, menu: QMenu, row: _TextRow) -> None:
        english_action = menu.addAction(self.tr("Back to the original English"), lambda: self._restore(row, ENGLISH))
        english_action.setEnabled(row.get_users_text(ENGLISH) is not None)
        french_action = menu.addAction(self.tr("Back to the original French"), lambda: self._restore(row, FRENCH))
        french_action.setEnabled(row.get_users_text(FRENCH) is not None)
        both_action = menu.addAction(self.tr("Back to both originals"), lambda: self._restore(row, *_TEXT_LANGUAGES))
        both_action.setEnabled(english_action.isEnabled() and french_action.isEnabled())

    def _on_text_typed(self, row: _TextRow, language: str, text: str) -> None:
        """Keep the user's text (the original again, or nothing: back to the original), refused when the app could
        not show it."""
        if text.strip() and text != row.get_original(language) and not is_translation_safe(row.entry.source, text):
            self.text_table.replace_row(row)  # the cell shows its text again
            self.status_label.setText(
                self.tr("Not changed: a text may only hold the placeholders of the original, such as {0}.").format(
                    "{0}"
                )
            )
            return
        if text.strip() and text != row.get_original(language):
            self._languages.overrides.set_text(language, row.entry.key, text)
            self.status_label.setText(self.tr("Saved: the app shows your text."))
        else:
            self._languages.overrides.remove_text(language, row.entry.key)
            self.status_label.setText(self.tr("Back to the original."))
        self._show_change(row.entry)

    def _restore(self, row: _TextRow, *languages: str) -> None:
        for language in languages:
            self._languages.overrides.remove_text(language, row.entry.key)
        self.status_label.setText(self.tr("Back to the original."))
        self._show_change(row.entry)

    def _show_change(self, entry: TranslationEntry) -> None:
        """The row shows the change, then the whole app does."""
        self.text_table.replace_row(self._build_row(entry))
        self._languages.apply_overrides()

    def _on_changes_only_toggled(self, is_checked: bool) -> None:
        self.text_table.set_row_filter((lambda row: bool(row.users_texts)) if is_checked else None)
