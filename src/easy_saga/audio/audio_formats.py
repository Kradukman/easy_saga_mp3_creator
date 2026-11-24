"""The audio formats a rush or a sound of the library can be in, told by the file extension."""

from pathlib import Path

# Lower-case extensions without the dot; all of them are read by libsndfile (soundfile) and played by Qt.
SUPPORTED_AUDIO_EXTENSIONS = ("wav", "aiff", "aif", "mp3", "flac", "ogg")


def is_supported_audio_file(file_path: Path) -> bool:
    """True when `file_path` is a file whose extension (any case) is a supported audio format."""
    return file_path.is_file() and has_supported_audio_extension(file_path)


def has_supported_audio_extension(file_path: Path) -> bool:
    """True when the extension (any case) is a supported audio format; the disk is not read (fast, for scans)."""
    return file_path.suffix.lower().removeprefix(".") in SUPPORTED_AUDIO_EXTENSIONS
