import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from easy_saga.i18n import DEFAULT_LANGUAGE, LanguageManager
from easy_saga.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName("EasySaga")
    app.setApplicationName("Easy Saga MP3 Creator")

    languages = LanguageManager()
    languages.set_language(QSettings().value("language", DEFAULT_LANGUAGE))

    window = MainWindow(languages)
    window.show()
    return app.exec()
