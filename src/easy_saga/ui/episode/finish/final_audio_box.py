"""The finished episode's audio file, shared by the Finish tabs: its name, Choose…, and drops of an audio file
anywhere on the feature (a `FileDrop` on the target the owner gives)."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from easy_saga.ui.common.audio_file_drop import ask_audio_files, get_dropped_audio_paths
from easy_saga.ui.common.file_drop import FileDrop
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_toolbar_margins
from easy_saga.ui.common.theme.style_state import set_text_role


class FinalAudioBox(QWidget):
    """The finished episode's audio file, shared by the Finish tabs: its name, Choose…, and drops."""

    audio_chosen = Signal(object)  # Path: a file chosen or dropped (not when `show_audio_path` is called)

    def __init__(self, drop_target: QWidget) -> None:
        super().__init__()
        self._audio_path: Path | None = None
        self.title_label = QLabel()
        set_text_role(self.title_label, "section")
        self.path_label = QLabel()
        self.path_label.setWordWrap(True)
        set_text_role(self.path_label, "muted")
        self.choose_button = QPushButton()
        self.choose_button.clicked.connect(self._choose_audio_file)
        box_layout = QHBoxLayout(self)
        apply_toolbar_margins(box_layout)
        box_layout.addWidget(self.title_label)
        box_layout.addWidget(self.path_label, stretch=1)
        box_layout.addWidget(self.choose_button)
        self.file_drop = FileDrop(drop_target, _get_one_dropped_audio_path)
        self.file_drop.files_dropped.connect(lambda dropped_paths: self._set_chosen(dropped_paths[0]))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    @property
    def audio_path(self) -> Path | None:
        """The finished episode's audio file, or None."""
        return self._audio_path

    def show_audio_path(self, audio_path: Path | None) -> None:
        """Show the episode's saved file (no `audio_chosen`)."""
        self._audio_path = audio_path
        self.retranslate()

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Finished episode:"))
        self.choose_button.setText(self.tr("Choose…"))
        self.choose_button.setToolTip(self.tr("Choose the finished episode's audio file (or drop it here)"))
        if self._audio_path is None:
            self.path_label.setText(self.tr("No audio file yet: drop the finished episode here, or choose it."))
            self.path_label.setToolTip("")
        else:
            file_name = self._audio_path.name
            is_there = self._audio_path.is_file()
            self.path_label.setText(file_name if is_there else self.tr("{0} (missing)").format(file_name))
            self.path_label.setToolTip(str(self._audio_path))

    def _choose_audio_file(self) -> None:
        start_folder = str(self._audio_path.parent) if self._audio_path else ""
        chosen_paths = ask_audio_files(self, self.tr("Choose the finished episode"), start_folder)
        if chosen_paths:
            self._set_chosen(chosen_paths[0])

    def _set_chosen(self, audio_path: Path) -> None:
        self.show_audio_path(audio_path)
        self.audio_chosen.emit(audio_path)


def _get_one_dropped_audio_path(event: QDragEnterEvent | QDropEvent) -> list[Path]:
    """One audio file dropped (several: refused, the episode has one)."""
    dropped_paths = get_dropped_audio_paths(event)
    return dropped_paths if len(dropped_paths) == 1 else []
