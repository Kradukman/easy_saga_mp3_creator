"""This computer's folders of the app, one way: its data (sound library list, AI caches, the user's themes), its local
data (the downloaded models: large, never to be copied to other computers) and its cache (waveforms, theme icons:
anything that can be computed again)."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths


def get_app_data_folder() -> Path:
    """The app's own data folder (the system's place for it)."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))


def get_app_local_data_folder() -> Path:
    """The app's data that stays on this computer: on Windows the local profile, not the roaming one a network or a
    synced folder copies (the models weigh gigabytes); the same folder as `get_app_data_folder` on macOS and Linux."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))


def get_app_cache_folder() -> Path:
    """The app's cache folder: what can be computed again (waveforms, model results)."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
