"""The sound library as a Reaper Media Explorer database (a ".ReaperFileList" text file), with the tags.

Format, as Reaper writes it (one line each, paths in double quotes):
    PATH "<a folder of the database>"
    FILE "<file path>" <size, low 32 bits> <size, high 32 bits> <modification time, low> <modification time, high>
    DATA "d:<description>" "g:<genre>" "u:<tags, separated by "; ">" "l:<length m:ss.mmm>"
The description is the sound's 3 best tags, the genre "SFX"; an untagged sound has no DATA line. A double quote in
a value would end it early: it becomes a single quote. Reaper reads the file again when the database is opened.
"""

from pathlib import Path

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound
from easy_saga.core.application.sound_library.sound_tag_fusion import TAG_SEPARATOR
from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.reaper.reaper_text import quote_for_reaper

DESCRIPTION_TAG_COUNT = 3
SOUND_GENRE = "SFX"
_LOW_32_BITS = 0xFFFFFFFF


def write_reaper_file_list(
    file_list_path: Path, library_folders: list[LibraryFolder], tags_by_path: dict[Path, list[str]]
) -> None:
    """Write every sound of the library folders, with its tags (`tags_by_path`), through a temporary file."""
    write_text_atomically(file_list_path, build_reaper_file_list(library_folders, tags_by_path))


def build_reaper_file_list(library_folders: list[LibraryFolder], tags_by_path: dict[Path, list[str]]) -> str:
    """The text of the `.ReaperFileList`: the library folders, then each sound with its tags when it has some."""
    lines = [f"PATH {quote_for_reaper(str(library_folder.path))}" for library_folder in library_folders]
    for library_folder in library_folders:
        for sound in library_folder.list_all_audio_files():
            lines.append(_build_file_line(sound))
            sound_tags = tags_by_path.get(sound.path, [])
            if sound_tags:
                lines.append(_build_data_line(sound, sound_tags))
    return "\n".join(lines) + "\n"


def _build_file_line(sound: LibrarySound) -> str:
    size_part = f"{sound.size_bytes & _LOW_32_BITS} {sound.size_bytes >> 32}"
    time_part = f"{sound.modified_seconds & _LOW_32_BITS} {sound.modified_seconds >> 32}"
    return f"FILE {quote_for_reaper(str(sound.path))} {size_part} {time_part}"


def _build_data_line(sound: LibrarySound, sound_tags: list[str]) -> str:
    data_values = [
        f"d:{TAG_SEPARATOR.join(sound_tags[:DESCRIPTION_TAG_COUNT])}",
        f"g:{SOUND_GENRE}",
        f"u:{TAG_SEPARATOR.join(sound_tags)}",
    ]
    if sound.analysis is not None:
        data_values.append(f"l:{_format_length(sound.analysis.duration_seconds)}")
    return "DATA " + " ".join(quote_for_reaper(data_value) for data_value in data_values)


def _format_length(seconds: float) -> str:
    """Reaper's length: m:ss.mmm."""
    minutes, rest_seconds = divmod(seconds, 60)
    return f"{int(minutes)}:{rest_seconds:06.3f}"
