"""Analyse sounds of the library one after the other in the background (Analyze, Analyze all), and stop on demand.

One sound at a time: each takes a few hundredths of a second, and the window shows its tags as soon as it is done
(`sound_analysed`). Stop empties the queue (the sound being analysed ends first). A sound that cannot be read is
counted and skipped. Sounds asked again while waiting are not queued twice.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from easy_saga.core.application.sound_library.file_name_words import NameWords
from easy_saga.core.application.sound_library.library_scan import LibrarySound
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.sound_analysis_settings import get_analysis_model_names, get_own_words
from easy_saga.ui.common.sound_models import analyze_library_sound, get_shared_sound_models


class SoundAnalysisQueue(QObject):
    """Analyses the library's sounds one after the other in the background, and stops on demand."""

    sound_analysed = Signal(object, object)  # (LibrarySound as queued, SoundAnalysis)
    progressed = Signal(int, int)  # (sounds done, sounds asked) since the queue was last empty
    finished = Signal(int)  # the queue is empty; how many sounds could not be read

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._waiting_sounds: list[tuple[LibrarySound, NameWords]] = []
        self._running_sound: LibrarySound | None = None
        self._done_count = 0
        self._asked_count = 0
        self._failed_count = 0

    def is_running(self) -> bool:
        """True while a sound is analysed."""
        return self._running_sound is not None

    def add_sounds(self, sounds: list[tuple[LibrarySound, NameWords]]) -> None:
        """Queue the sounds (each with its name's words) not already waiting or running; starts if idle."""
        queued_paths = {sound.path for sound, _name_words in self._waiting_sounds}
        if self._running_sound is not None:
            queued_paths.add(self._running_sound.path)
        new_sounds = [(sound, name_words) for sound, name_words in sounds if sound.path not in queued_paths]
        self._waiting_sounds.extend(new_sounds)
        self._asked_count += len(new_sounds)
        if new_sounds and self._running_sound is None:
            self._start_next()
        self.progressed.emit(self._done_count, self._asked_count)

    def stop(self) -> None:
        """Forget the waiting sounds; the one being analysed ends, then `finished`."""
        self._asked_count -= len(self._waiting_sounds)
        self._waiting_sounds.clear()
        self.progressed.emit(self._done_count, self._asked_count)

    def _start_next(self) -> None:
        if not self._waiting_sounds:
            self._end()
            return
        self._running_sound, name_words = self._waiting_sounds.pop(0)
        analysis_task = BackgroundTask(
            analyze_library_sound,
            self._running_sound,
            name_words,
            get_shared_sound_models(),
            get_own_words(),
            get_analysis_model_names(),
        )
        analysis_task.signals.succeeded.connect(partial(self._on_analysed, self._running_sound))
        analysis_task.signals.failed.connect(partial(self._on_failed, self._running_sound.path))
        analysis_task.start()

    def _on_analysed(self, sound: LibrarySound, analysis: object) -> None:
        self.sound_analysed.emit(sound, analysis)
        self._count_done()

    def _on_failed(self, _sound_path: Path, _error_message: str) -> None:
        self._failed_count += 1
        self._count_done()

    def _count_done(self) -> None:
        self._running_sound = None
        self._done_count += 1
        self.progressed.emit(self._done_count, self._asked_count)
        self._start_next()

    def _end(self) -> None:
        failed_count = self._failed_count
        self._done_count = self._asked_count = self._failed_count = 0
        self.finished.emit(failed_count)
