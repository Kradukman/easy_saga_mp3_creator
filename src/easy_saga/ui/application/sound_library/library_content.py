"""What the sound library holds: each library folder's latest list (saved or scanned) and the sounds' analyses.

On opening, the saved list (`core/.../library_index.py`, app data folder) is shown at once; each folder is then
scanned again in the background, and the new scan keeps the analysis of the unchanged files. The list is saved after
each scan and after the analyses (`save_soon`: at most every `_SAVE_DELAY_MS`, so a long analysis is not lost).
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal

from easy_saga.core.application.sound_library.file_name_words import NameWords, get_name_words
from easy_saga.core.application.sound_library.library_index import (
    load_library_index,
    merge_scan,
    needs_analysis,
    save_library_index,
    set_sound_analysis,
    set_sound_correction,
    set_sound_gain,
)
from easy_saga.core.application.sound_library.sound_tag_fusion import FusionSettings
from easy_saga.core.application.sound_library.sound_tagging import SoundTagging, build_library_tagging
from easy_saga.core.application.sound_library.tag_corrections import TagCorrection
from easy_saga.core.application.sound_library.library_scan import (
    LibraryFolder,
    LibrarySound,
    SoundAnalysis,
    scan_library_folder,
)
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.sound_analysis_settings import get_library_index_path

_SAVE_DELAY_MS = 5000


class LibraryContent(QObject):
    """What the sound library holds: each library folder's latest list and the sounds' analyses, saved soon after a
    change.
    """

    folder_listed = Signal(object)  # LibraryFolder: a library folder's list, saved or newly scanned
    content_changed = Signal()  # folders scanned or forgotten, sounds analysed: the counts changed

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._listed_folders: dict[Path, LibraryFolder] = {}  # per library folder, its latest list
        self._latest_scan_numbers: dict[Path, int] = {}  # per library folder: the scan whose result is kept
        self._running_scans: set[Path] = set()
        self._saved_folders = {folder.path: folder for folder in load_library_index(get_library_index_path())}
        self._save_timer = QTimer(self, singleShot=True, interval=_SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self.save_now)
        QCoreApplication.instance().aboutToQuit.connect(self._save_if_pending)

    def show_and_scan(self, library_folders: list[Path]) -> None:
        """Forget the folders not listed; show the saved or known list of the others at once, then scan them."""
        self._forget_folders_not_in(library_folders)
        for library_folder in library_folders:
            known_folder = self._listed_folders.get(library_folder) or self._saved_folders.get(library_folder)
            if known_folder is not None:
                self._listed_folders[library_folder] = known_folder
                self.folder_listed.emit(known_folder)
            self._start_scan(library_folder)
        self.content_changed.emit()

    def scan_new_folders(self, library_folders: list[Path], added_folders: list[Path]) -> None:
        """Forget the folders removed, scan the folders added."""
        self._forget_folders_not_in(library_folders)
        for added_folder in added_folders:
            self._start_scan(added_folder)
        self.content_changed.emit()

    def forget_folders_not_in(self, library_folders: list[Path]) -> None:
        """Forget the folders no longer in the library, and save."""
        self._forget_folders_not_in(library_folders)
        self.save_soon()
        self.content_changed.emit()

    def is_scanning(self) -> bool:
        """True while a folder is scanned."""
        return bool(self._running_scans)

    def is_listed(self, library_folder: Path) -> bool:
        """True when the folder's list is known (saved or scanned)."""
        return library_folder in self._listed_folders

    def list_folders(self) -> list[LibraryFolder]:
        """The library folders' latest lists."""
        return list(self._listed_folders.values())

    def list_sounds_to_analyse(self, folder: LibraryFolder, model_names: tuple[str, ...]) -> list[LibrarySound]:
        """The sounds of `folder` and of its subfolders not yet analysed with these models."""
        return [sound for sound in folder.list_all_audio_files() if needs_analysis(sound, model_names)]

    def list_name_texts(self) -> list[str]:
        """Each sound's file name, and the folder names below its library folder (the words of the library)."""
        texts = []
        for library_folder in self._listed_folders.values():
            for sound in library_folder.list_all_audio_files():
                texts += [sound.path.stem, *sound.path.parent.relative_to(library_folder.path).parts]
        return texts

    def find_sounds(self, sound_paths: list[Path]) -> list[LibrarySound]:
        """The listed sounds at these paths (those no longer listed are left out)."""
        wanted_paths = set(sound_paths)
        return [
            sound
            for library_folder in self._listed_folders.values()
            for sound in library_folder.list_all_audio_files()
            if sound.path in wanted_paths
        ]

    def add_name_words(
        self, sounds: list[LibrarySound], user_glossary: dict[str, str]
    ) -> list[tuple[LibrarySound, NameWords]]:
        """Each sound with the English words of its name (`file_name_words.py`), for its analysis."""
        sounds_with_names: list[tuple[LibrarySound, NameWords]] = []
        for sound in sounds:
            library_folder = self._find_library_folder(sound.path)
            library_path = library_folder.path if library_folder is not None else sound.path.parent
            sounds_with_names.append((sound, get_name_words(sound.path, library_path, user_glossary)))
        return sounds_with_names

    def set_analysis(self, sound: LibrarySound, analysis: SoundAnalysis) -> LibrarySound | None:
        """Keep the analysis with the sound; the sound as now listed, or None if it changed or left the library."""
        library_folder = self._find_library_folder(sound.path)
        if library_folder is None or not set_sound_analysis(library_folder, sound, analysis):
            return None
        self.save_soon()
        return next(listed for listed in library_folder.list_all_audio_files() if listed.path == sound.path)

    def set_corrections(self, corrections: dict[Path, TagCorrection | None]) -> None:
        """Keep the user's tag corrections with their sounds (None: the sound's tags as the models give them)."""
        for sound_path, correction in corrections.items():
            library_folder = self._find_library_folder(sound_path)
            if library_folder is not None:
                set_sound_correction(library_folder, sound_path, correction)
        self.save_soon()

    def set_gain(self, sound_path: Path, gain_passages: tuple[tuple[float, float, float], ...]) -> None:
        """Keep the volume changes made in the player with the sound."""
        library_folder = self._find_library_folder(sound_path)
        if library_folder is not None and set_sound_gain(library_folder, sound_path, gain_passages):
            self.save_soon()

    def build_tagging(self, fusion_settings: FusionSettings) -> SoundTagging:
        """What gives each sound its tags now: the settings, and the corrected sounds the others learn from."""
        return build_library_tagging(self._listed_folders.values(), fusion_settings)

    def save_soon(self) -> None:
        """Save in a moment, once for several changes."""
        if not self._save_timer.isActive():
            self._save_timer.start()

    def save_now(self) -> None:
        """Save the library's lists now."""
        self._save_timer.stop()
        save_library_index(get_library_index_path(), self.list_folders())

    def _save_if_pending(self) -> None:
        """The app quits: the analyses waiting for their save are written now."""
        if self._save_timer.isActive():
            self.save_now()

    def _find_library_folder(self, sound_path: Path) -> LibraryFolder | None:
        return next((f for path, f in self._listed_folders.items() if sound_path.is_relative_to(path)), None)

    def _start_scan(self, library_folder: Path) -> None:
        """Scan `library_folder` in the background; only the result of its latest scan is kept."""
        scan_number = self._latest_scan_numbers.get(library_folder, 0) + 1
        self._latest_scan_numbers[library_folder] = scan_number
        self._running_scans.add(library_folder)
        scan_task = BackgroundTask(scan_library_folder, library_folder)
        scan_task.signals.succeeded.connect(partial(self._on_scan_finished, library_folder, scan_number))
        scan_task.signals.failed.connect(partial(self._on_scan_failed, library_folder, scan_number))
        scan_task.start()

    def _on_scan_finished(self, library_folder: Path, scan_number: int, scanned_folder: LibraryFolder) -> None:
        if self._latest_scan_numbers.get(library_folder) != scan_number:
            return  # a newer scan was started, or the folder was removed
        self._running_scans.discard(library_folder)
        known_folder = self._listed_folders.get(library_folder) or self._saved_folders.get(library_folder)
        self._listed_folders[library_folder] = merge_scan(scanned_folder, known_folder)
        self.folder_listed.emit(self._listed_folders[library_folder])
        self.save_now()
        self.content_changed.emit()

    def _on_scan_failed(self, library_folder: Path, scan_number: int, _error_message: str) -> None:
        """A folder that cannot be read shows as empty (the scan itself skips unreadable subfolders)."""
        self._on_scan_finished(library_folder, scan_number, LibraryFolder(library_folder))

    def _forget_folders_not_in(self, library_folders: list[Path]) -> None:
        known_folders = set(self._latest_scan_numbers) | set(self._listed_folders)
        for forgotten_folder in known_folders - set(library_folders):
            self._latest_scan_numbers.pop(forgotten_folder, None)
            self._listed_folders.pop(forgotten_folder, None)
            self._saved_folders.pop(forgotten_folder, None)
            self._running_scans.discard(forgotten_folder)
