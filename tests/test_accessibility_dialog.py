"""Help ▸ Accessibility…: the accessibility statement, in the app's language (EN 301 549 clause 12)."""

from easy_saga.help import HELP_FOLDER, read_help_text
from easy_saga.i18n import LanguageManager
from easy_saga.ui.main_window import MainWindow
from main_window_fixtures import _build_window


def test_help_accessibility_shows_the_statement(qtbot):
    window = _build_window(qtbot)

    window.menus.accessibility_action.trigger()

    dialog = window.accessibility_dialog
    assert dialog.isVisible()
    assert "EN 301 549" in dialog.statement_view.toPlainText()
    assert window.menus.help_menu.title() == "&Help"
    dialog.close()


def test_the_statement_follows_the_language(qtbot, qapp):
    languages = LanguageManager()
    window = MainWindow(languages)
    qtbot.addWidget(window)

    try:
        assert languages.set_language("fr")
        qapp.processEvents()
        window.menus.accessibility_action.trigger()

        assert "Déclaration d'accessibilité" in window.accessibility_dialog.statement_view.toPlainText()
        assert window.menus.help_menu.title() == "&Aide"
    finally:
        window.accessibility_dialog.close()
        languages.set_language("en")


def test_a_language_without_a_statement_reads_the_english_one():
    assert read_help_text("accessibility", "de") == read_help_text("accessibility", "en")


def test_both_statements_list_the_same_sections():
    english, french = ((HELP_FOLDER / f"accessibility.{code}.md").read_text(encoding="utf-8") for code in ("en", "fr"))

    def count_headings(text: str) -> int:
        return sum(line.startswith("#") for line in text.splitlines())

    assert count_headings(english) == count_headings(french)
