"""The app's entry point: the Qt application, the saved theme and language, then the main window."""

import multiprocessing
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from easy_saga.i18n import DEFAULT_LANGUAGE, LanguageManager
from easy_saga.ui.common.app_folders import get_app_data_folder
from easy_saga.ui.common.theme.active_theme import apply_saved_theme
from easy_saga.ui.common.main_thread_garbage_collector import MainThreadGarbageCollector
from easy_saga.ui.main_window import MainWindow

TRANSLATIONS_FILE_NAME = "translations.json"


def main() -> int:
    """Start the app and run it until its window closes; returns Qt's exit code."""
    multiprocessing.freeze_support()  # a packaged app's linking process (`dialog_linking.py`) starts here
    app = QApplication(sys.argv)
    app.setOrganizationName("EasySaga")
    app.setApplicationName("Easy Saga MP3 Creator")
    # Background tasks must never destroy Qt objects: garbage is collected on the GUI thread only.
    _garbage_collector = MainThreadGarbageCollector(app)  # kept alive until the app quits
    apply_saved_theme(app)  # style, palette and stylesheet of the saved theme and appearance

    languages = LanguageManager(get_app_data_folder() / TRANSLATIONS_FILE_NAME)  # the texts the user rewrote
    languages.set_language(QSettings().value("language", DEFAULT_LANGUAGE))

    window = MainWindow(languages)
    window.show()
    return app.exec()
