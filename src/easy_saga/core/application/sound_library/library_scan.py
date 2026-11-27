"""Scan a folder of the sound library and its subfolders for audio files (no Qt; run in the background).

Rules of the scan:
- an audio file is told by its extension (`audio_formats.SUPPORTED_AUDIO_EXTENSIONS`, any case);
- hidden files and folders (name starting with ".") are skipped;
- a symbolic link to a folder is not followed (a link back to a parent folder would never end);
- a folder that cannot be read is skipped;
- a subfolder with no audio file anywhere below it is left out (the library only shows what holds sounds);
- folders and files are sorted by name, ignoring case.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from easy_saga.audio.audio_formats import has_supported_audio_extension
from easy_saga.core.application.sound_library.tag_corrections import TagCorrection


@dataclass(frozen=True)
class SoundAnalysis:
    """What the sound models heard in a sound (`ml/sound_analysis.py`), kept with the sound in the library list.

    Attributes:
        model_names: The models that made it: another model means the sound is to be analysed again.
        tagger_scores: CED's best AudioSet labels and their probability, best first.
        clap_scores: CLAP's best words and their similarity, best first.
        clap_vector: The sound's CLAP vector (512 values), to compare it later with any text.
        duration_seconds: Length of the sound.
        name_words: The English words of its file name (`file_name_words.py`; empty: the name means nothing).
        name_label_scores: How close each kept label is to the name, for CLAP (text to text, about 0.1–0.9).
    """

    model_names: tuple[str, ...]
    tagger_scores: dict[str, float]
    clap_scores: dict[str, float]
    clap_vector: tuple[float, ...]
    duration_seconds: float
    name_words: tuple[str, ...] = ()
    name_label_scores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class LibrarySound:
    """An audio file of the library, with its size and modification time read during the scan (listing it needs no
    disk access), and its analysis once analysed (kept while the file is unchanged: same size and time)."""

    path: Path
    size_bytes: int
    modified_seconds: int = 0
    analysis: SoundAnalysis | None = None
    correction: TagCorrection | None = None  # the user's added / removed tags (kept even if the file changes)
    # The volume changes made in the player: (start seconds, end seconds, dB) passages, in time order (kept like the
    # correction). Plain numbers: what they mean is the rushes' gain model (`core/episode/rushes/rush_gain.py`).
    gain_passages: tuple[tuple[float, float, float], ...] = ()

    def is_same_file_as(self, other_sound: "LibrarySound") -> bool:
        """Same path, size and modification time: an analysis of one is valid for the other."""
        return (self.path, self.size_bytes, self.modified_seconds) == (
            other_sound.path,
            other_sound.size_bytes,
            other_sound.modified_seconds,
        )


@dataclass
class LibraryFolder:
    """A scanned folder: its own audio files and its subfolders holding sounds."""

    path: Path
    audio_files: list[LibrarySound] = field(default_factory=list)
    subfolders: list["LibraryFolder"] = field(default_factory=list)

    def count_audio_files(self) -> int:
        """The audio files of this folder and of every folder below it."""
        return len(self.audio_files) + sum(subfolder.count_audio_files() for subfolder in self.subfolders)

    def count_folders(self) -> int:
        """This folder and every folder below it."""
        return 1 + sum(subfolder.count_folders() for subfolder in self.subfolders)

    def list_all_audio_files(self) -> list[LibrarySound]:
        """The audio files of this folder, then those of its subfolders, in tree order."""
        all_audio_files = list(self.audio_files)
        for subfolder in self.subfolders:
            all_audio_files.extend(subfolder.list_all_audio_files())
        return all_audio_files


def scan_library_folder(folder_path: Path) -> LibraryFolder:
    """`folder_path` with its audio files and, recursively, its subfolders that hold sounds."""
    scanned_folder = LibraryFolder(folder_path)
    for entry in _list_visible_entries(folder_path):
        if entry.is_dir(follow_symlinks=False):
            subfolder = scan_library_folder(Path(entry.path))
            if subfolder.count_audio_files():
                scanned_folder.subfolders.append(subfolder)
        elif entry.is_file() and has_supported_audio_extension(Path(entry.name)):
            file_status = entry.stat()
            scanned_folder.audio_files.append(
                LibrarySound(Path(entry.path), file_status.st_size, int(file_status.st_mtime))
            )
    return scanned_folder


def _list_visible_entries(folder_path: Path) -> list[os.DirEntry]:
    """The entries of the folder not hidden, sorted by name ignoring case; [] if the folder cannot be read."""
    try:
        with os.scandir(folder_path) as folder_entries:
            visible_entries = [entry for entry in folder_entries if not entry.name.startswith(".")]
    except OSError:
        return []
    return sorted(visible_entries, key=lambda entry: entry.name.casefold())
