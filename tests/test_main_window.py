import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from easy_saga.i18n import LanguageManager
from easy_saga.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_language_switch_updates_labels(app):
    languages = LanguageManager()
    window = MainWindow(languages)
    assert window.tabs.tabText(1) == "Rushes"

    assert languages.set_language("fr")
    app.processEvents()
    assert window.tabs.tabText(1) == "Rushs"
    assert window.language_menu.title() == "&Langue"

    assert languages.set_language("en")
    app.processEvents()
    assert window.tabs.tabText(1) == "Rushes"
