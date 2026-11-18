"""Application ▸ Sound library…: placeholder of the sound library (application-wide, shared by every project)."""

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget

_WINDOW_SIZE = (500, 200)


class SoundLibraryWindow(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        QVBoxLayout(self).addWidget(self.message_label)
        self.resize(*_WINDOW_SIZE)
        self.retranslate()

    def show_window(self) -> None:
        self.show()
        self.raise_()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Sound library"))
        self.message_label.setText(self.tr("Coming soon: the sound design and music library, shared by all your projects."))
