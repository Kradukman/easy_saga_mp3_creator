"""Language ▸ Edit translations…: every text of the app, rewritten in English or French and shown at once in the
whole app, back to the original, a placeholder the original lacks refused, searched and filtered."""

import json

import pytest

from easy_saga.i18n import TRANSLATION_SOURCE_PATH, LanguageManager
from easy_saga.i18n.translation_catalog import read_ts_entries
from easy_saga.ui.main_window import MainWindow

ENGLISH_COLUMN, FRENCH_COLUMN = 2, 3


@pytest.fixture
def opened_editor(qtbot, qapp, tmp_path):
    """The main window with its translation editor shown; the texts rewritten go to a file of `tmp_path`."""
    languages = LanguageManager(tmp_path / "translations.json")
    languages.set_language("en")
    window = MainWindow(languages)
    qtbot.addWidget(window)
    window.menus.edit_translations_action.trigger()
    yield window, languages
    window.translation_editor_dialog.close()
    languages.set_language("en")
    qapp.removeTranslator(languages.overrides)


def _find_row(window: MainWindow, context: str, source: str):
    return next(
        row
        for row in window.translation_editor_dialog.text_table.rows
        if row.entry.context == context and row.entry.source == source
    )


def _type(window: MainWindow, row, column_number: int, text: str) -> None:
    window.translation_editor_dialog.text_table.columns[column_number].edit_text(row, text)


def test_the_menu_opens_every_text_of_the_app(opened_editor):
    window, _languages = opened_editor
    dialog = window.translation_editor_dialog
    assert dialog.isVisible()
    assert window.menus.edit_translations_action.text() == "Edit translations…"
    assert len(dialog.text_table.rows) == len(read_ts_entries(TRANSLATION_SOURCE_PATH))
    assert dialog.text_table.view.wordWrap()
    file_row = dialog.text_table.list_shown_rows()[
        dialog.text_table.rows.index(_find_row(window, "MainMenus", "&File"))
    ]
    assert file_row == ["Main menus", "Menu bar", "&File", "&Fichier"]


def test_a_french_text_rewritten_shows_at_once_and_is_saved(opened_editor, qapp, tmp_path):
    window, languages = opened_editor
    languages.set_language("fr")
    qapp.processEvents()
    _type(window, _find_row(window, "MainMenus", "&File"), FRENCH_COLUMN, "&Dossier")
    qapp.processEvents()

    assert window.menus.file_menu.title() == "&Dossier"
    saved = json.loads((tmp_path / "translations.json").read_text(encoding="utf-8"))
    assert saved["fr"] == [{"context": "MainMenus", "source": "&File", "comment": "", "text": "&Dossier"}]
    french_column = window.translation_editor_dialog.text_table.columns[FRENCH_COLUMN]
    assert "&Fichier" in french_column.tooltip(_find_row(window, "MainMenus", "&File"))  # the original

    window.translation_editor_dialog._restore(_find_row(window, "MainMenus", "&File"), "fr")
    qapp.processEvents()
    assert window.menus.file_menu.title() == "&Fichier"


def test_an_english_text_rewritten_then_typed_back(opened_editor, qapp):
    window, languages = opened_editor
    _type(window, _find_row(window, "MainMenus", "&File"), ENGLISH_COLUMN, "&Files")
    qapp.processEvents()
    assert window.menus.file_menu.title() == "&Files"
    assert languages.overrides.get_text("en", ("MainMenus", "&File", "")) == "&Files"

    _type(window, _find_row(window, "MainMenus", "&File"), ENGLISH_COLUMN, "&File")  # the original again
    qapp.processEvents()
    assert window.menus.file_menu.title() == "&File"
    assert languages.overrides.count_texts() == 0


def test_a_placeholder_the_original_lacks_is_refused(opened_editor):
    window, languages = opened_editor
    dialog = window.translation_editor_dialog
    row = next(row for row in dialog.text_table.rows if "{0}" in row.entry.source)
    _type(window, row, FRENCH_COLUMN, "{7} oups")

    assert languages.overrides.count_texts() == 0
    assert dialog.status_label.text().startswith("Not changed")


def test_search_and_only_my_changes(opened_editor):
    window, _languages = opened_editor
    dialog = window.translation_editor_dialog
    _type(window, _find_row(window, "MainMenus", "&File"), FRENCH_COLUMN, "&Dossier")

    dialog.changes_only_box.setChecked(True)
    assert dialog.text_table.count_shown() == 1
    dialog.changes_only_box.setChecked(False)
    dialog.search_field.setText("Accessibility statement")
    assert 0 < dialog.text_table.count_shown() < 5


def test_the_editor_follows_the_language(opened_editor, qapp):
    window, languages = opened_editor
    languages.set_language("fr")
    qapp.processEvents()
    assert window.translation_editor_dialog.windowTitle() != "Edit translations"
