"""Search the sound library for a sound cue, in the background (the window never waits).

The search reads the library's saved list (View ▸ Sound library…), gives each analysed sound its tags as the
library does, and lets CLAP rank them (`library_sound_ranking.py`). The first search loads CLAP's text model (about
a second); the words' vectors are cached on disk, so the next searches take tens of milliseconds.

"Suggest" replaces the cue's suggestions with the best sounds now; "Suggest others" adds the next best ones. The
result goes to the cue it was asked for, even when another cue is chosen meanwhile.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from easy_saga.core.application.sound_library.library_index import load_library_index
from easy_saga.core.episode.sound_design.library_sound_ranking import LibrarySearch, search_library
from easy_saga.core.episode.sound_design.sound_cues import SoundCue
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.sound_analysis_settings import get_fusion_settings, get_library_index_path
from easy_saga.ui.common.sound_models import are_sound_models_downloaded, get_shared_sound_models

SUGGEST, SUGGEST_OTHERS = "suggest", "others"

# Background task: (the cue's English words, the paths to leave out) → what the library has.
LibrarySearcher = Callable[[tuple[str, ...], set[str]], LibrarySearch]


def search_user_library(query_words: tuple[str, ...], excluded_paths: set[str]) -> LibrarySearch:
    """Background task: the user's library, with the tag settings and the CLAP model of this computer."""
    sound_models = get_shared_sound_models()
    library_folders = load_library_index(get_library_index_path())
    search = search_library(
        library_folders, get_fusion_settings(), sound_models.word_embedder.embed, query_words, excluded_paths
    )
    sound_models.word_cache.save()
    return search


class LibraryRecommender(QObject):
    """Searches the sound library for a sound cue, in the background."""

    search_finished = Signal(object, str, object)  # SoundCue, SUGGEST or SUGGEST_OTHERS, LibrarySearch
    search_failed = Signal(object, str)  # SoundCue, error message

    def __init__(
        self,
        parent: QObject | None = None,
        search: LibrarySearcher = search_user_library,
        are_models_ready: Callable[[], bool] = are_sound_models_downloaded,
    ) -> None:
        super().__init__(parent)
        self._search = search
        self.are_models_ready = are_models_ready
        self._waiting: list[tuple[SoundCue, str, set[str]]] = []  # one search at a time, in order
        self._searched_cues: set[SoundCue] = set()  # searches running or waiting

    def is_searching(self, sound_cue: SoundCue | None = None) -> bool:
        """A search runs (for this cue, when given)."""
        return sound_cue in self._searched_cues if sound_cue is not None else bool(self._searched_cues)

    def search(self, sound_cue: SoundCue, mode: str, excluded_paths: set[str]) -> None:
        """Look for sounds for this cue (nothing when one already runs for it)."""
        if sound_cue in self._searched_cues:
            return
        self._searched_cues.add(sound_cue)
        self._waiting.append((sound_cue, mode, set(excluded_paths)))
        if len(self._waiting) == 1:
            self._start_next()

    def _start_next(self) -> None:
        sound_cue, mode, excluded_paths = self._waiting[0]
        search_task = BackgroundTask(self._search, sound_cue.english_words, excluded_paths)
        search_task.signals.succeeded.connect(lambda found: self._on_found(sound_cue, mode, found))
        search_task.signals.failed.connect(lambda error_message: self._on_failed(sound_cue, error_message))
        search_task.start()

    def _on_found(self, sound_cue: SoundCue, mode: str, library_search: LibrarySearch) -> None:
        self._end_search(sound_cue)
        self.search_finished.emit(sound_cue, mode, library_search)

    def _on_failed(self, sound_cue: SoundCue, error_message: str) -> None:
        self._end_search(sound_cue)
        self.search_failed.emit(sound_cue, error_message)

    def _end_search(self, sound_cue: SoundCue) -> None:
        self._searched_cues.discard(sound_cue)
        self._waiting.pop(0)
        if self._waiting:
            self._start_next()
