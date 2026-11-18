import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from easy_saga.i18n import DEFAULT_LANGUAGE, LanguageManager
from easy_saga.ui.common.color_theme import (
    COLOR_THEME_SETTING,
    DEFAULT_COLOR_THEME,
    apply_color_theme,
    use_cross_platform_style,
)
from easy_saga.ui.common.main_thread_garbage_collector import MainThreadGarbageCollector
from easy_saga.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName("EasySaga")
    app.setApplicationName("Easy Saga MP3 Creator")
    use_cross_platform_style(app)
    # Background tasks must never destroy Qt objects: garbage is collected on the GUI thread only.
    _garbage_collector = MainThreadGarbageCollector(app)  # kept alive until the app quits
    apply_color_theme(QSettings().value(COLOR_THEME_SETTING, DEFAULT_COLOR_THEME))

    languages = LanguageManager()
    languages.set_language(QSettings().value("language", DEFAULT_LANGUAGE))

    window = MainWindow(languages)
    window.show()
    return app.exec()
