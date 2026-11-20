"""The audio formats a rush can be in, told by the file extension."""

from pathlib import Path

# Lower-case extensions without the dot; all of them are read by libsndfile (soundfile) and played by Qt.
SUPPORTED_AUDIO_EXTENSIONS = ("wav", "aiff", "aif", "mp3", "flac", "ogg")


def is_supported_audio_file(file_path: Path) -> bool:
    """True when `file_path` is a file whose extension (any case) is a supported audio format."""
    return file_path.is_file() and file_path.suffix.lower().removeprefix(".") in SUPPORTED_AUDIO_EXTENSIONS
