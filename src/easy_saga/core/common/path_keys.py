"""One file path written two ways found equal: the key to compare paths that come from different programs.

The app keeps a rush's path as it was chosen; Reaper writes it in its project its own way. On Windows
"C:\\Rushes\\a.wav", "c:/rushes/A.wav" and "C:\\Rushes\\.\\a.wav" are the same file: their keys are equal. On macOS and
Linux the key only tidies the separators ("a//b" → "a/b") and keeps the case (their file systems may tell "A.wav" from
"a.wav").
"""

import os


def make_path_key(path: str) -> str:
    """The path as compared: normalized, and lower case where the system ignores the case (Windows)."""
    return os.path.normcase(os.path.normpath(path))
