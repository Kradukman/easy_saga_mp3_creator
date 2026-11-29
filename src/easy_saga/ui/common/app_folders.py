"""This computer's folders of the app, one way: its data (models, sound library list, AI caches, the user's themes)
and its cache (waveforms, theme icons: anything that can be computed again)."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths


def get_app_data_folder() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))


def get_app_cache_folder() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
