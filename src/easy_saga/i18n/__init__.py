"""UI translations (Qt Linguist .ts sources compiled to .qm)."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QTranslator

I18N_DIR = Path(__file__).parent
LANGUAGES = {"en": "English", "fr": "Français"}
DEFAULT_LANGUAGE = "en"


class LanguageManager:
    """Installs the translator for the chosen language on the running app.

    English is the source language, so it needs no translator.
    Widgets update by handling QEvent.LanguageChange.
    """

    def __init__(self) -> None:
        self._translator: QTranslator | None = None
        self.current = DEFAULT_LANGUAGE

    def set_language(self, code: str) -> bool:
        app = QCoreApplication.instance()
        if self._translator is not None:
            app.removeTranslator(self._translator)
            self._translator = None
        if code != DEFAULT_LANGUAGE:
            translator = QTranslator()
            if not translator.load(str(I18N_DIR / f"easy_saga_{code}.qm")):
                self.current = DEFAULT_LANGUAGE
                return False
            app.installTranslator(translator)
            self._translator = translator
        self.current = code
        return True
