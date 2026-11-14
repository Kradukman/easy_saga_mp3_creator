"""UI translations (Qt Linguist .ts sources compiled to .qm)."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

I18N_DIR = Path(__file__).parent
LANGUAGES = {"en": "English", "fr": "Français"}
DEFAULT_LANGUAGE = "en"


class LanguageManager:
    """Installs the translators for the chosen language on the running app.

    English is the source language, so it needs no translator. Besides the app's
    own texts, Qt's built-in texts ("Copy", "Select All", "Undo"...) are translated
    with the files shipped with Qt. Widgets update by handling QEvent.LanguageChange.
    """

    def __init__(self) -> None:
        self._translators: list[QTranslator] = []
        self.current = DEFAULT_LANGUAGE

    def set_language(self, code: str) -> bool:
        """Switch the app to `code`; return False (and stay in English) if its file is missing."""
        app = QCoreApplication.instance()
        for translator in self._translators:
            app.removeTranslator(translator)
        self._translators = []
        if code != DEFAULT_LANGUAGE:
            app_translator = QTranslator()
            if not app_translator.load(str(I18N_DIR / f"easy_saga_{code}.qm")):
                self.current = DEFAULT_LANGUAGE
                return False
            self._install_translator(app_translator)
            self._install_qt_builtin_translator(code)
        self.current = code
        return True

    def _install_translator(self, translator: QTranslator) -> None:
        QCoreApplication.instance().installTranslator(translator)
        self._translators.append(translator)

    def _install_qt_builtin_translator(self, code: str) -> None:
        """Translate Qt's own texts (context menus, undo) when Qt ships that language."""
        qt_translations_folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        qt_builtin_translator = QTranslator()
        if qt_builtin_translator.load(f"qtbase_{code}", qt_translations_folder):
            self._install_translator(qt_builtin_translator)
