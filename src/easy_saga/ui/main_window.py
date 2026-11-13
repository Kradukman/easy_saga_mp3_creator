from PySide6.QtCore import QEvent, QSettings
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QLabel, QMainWindow, QTabWidget

from easy_saga.i18n import LANGUAGES, LanguageManager


class MainWindow(QMainWindow):
    def __init__(self, languages: LanguageManager) -> None:
        super().__init__()
        self._languages = languages
        self.resize(1100, 700)

        self.tabs = QTabWidget()
        self._tab_labels = [QLabel() for _ in range(4)]
        for label in self._tab_labels:
            self.tabs.addTab(label, "")
        self.setCentralWidget(self.tabs)

        self.file_menu = self.menuBar().addMenu("")
        self.quit_action = QAction(self)
        self.quit_action.triggered.connect(self.close)
        self.file_menu.addAction(self.quit_action)

        self.language_menu = self.menuBar().addMenu("")
        group = QActionGroup(self)
        for code, name in LANGUAGES.items():
            action = QAction(name, self, checkable=True)
            action.setChecked(code == languages.current)
            action.triggered.connect(lambda _checked, c=code: self._change_language(c))
            group.addAction(action)
            self.language_menu.addAction(action)

        self.retranslate()

    def _change_language(self, code: str) -> None:
        if self._languages.set_language(code):
            QSettings().setValue("language", code)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Easy Saga MP3 Creator"))
        self.file_menu.setTitle(self.tr("&File"))
        self.quit_action.setText(self.tr("&Quit"))
        self.language_menu.setTitle(self.tr("&Language"))
        titles = [
            self.tr("Script"),
            self.tr("Rushes"),
            self.tr("Montage"),
            self.tr("Sound library"),
        ]
        for i, title in enumerate(titles):
            self.tabs.setTabText(i, title)
            self._tab_labels[i].setText(self.tr("Coming soon: {0}").format(title))
