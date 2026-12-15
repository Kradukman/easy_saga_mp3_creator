"""Every version of the configuration files, beside them: config/history/<file>/<date and time>_<reason>.toml.

A version is kept before the app changes a file, and when a file is loaded with a content not kept yet (edited by hand).
The same content twice in a row is one version. A version that cannot be written is told in the log: it never stops the
app from opening.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

from easy_saga.core.common.configuration.loading import get_file_path, list_file_names
from easy_saga.core.common.file_writing import FILE_DATE_FORMAT, format_file_date, write_file_atomically

HISTORY_FOLDER_NAME = "history"
_DATE_FORMAT = FILE_DATE_FORMAT
_TICK = timedelta(microseconds=1)  # the smallest step of a version's date
_logger = logging.getLogger(__name__)


class VersionReason(Enum):
    """Why a version of a configuration file was kept in its history."""

    LOADED = "loaded"  # found in this state: edited by hand, or copied there
    IMPORTED = "imported"
    REUSED = "reused"  # from another project
    RESTORED = "restored"
    RESET = "reset"  # before going back to the defaults


@dataclass(frozen=True)
class ConfigurationVersion:
    """A kept version; `reason`: what put the file in this state."""

    file_path: Path
    kept_at: datetime
    reason: VersionReason


def list_versions(folder: Path, file_name: str) -> list[ConfigurationVersion]:
    """The versions of a file of this configuration folder, the newest first."""
    versions = []
    for version_path in _get_history_folder(folder, file_name).glob("*.toml"):
        date_text, _separator, reason_text = version_path.stem.partition("_")
        try:
            kept_at = datetime.strptime(date_text, _DATE_FORMAT)
            versions.append(ConfigurationVersion(version_path, kept_at, VersionReason(reason_text)))
        except ValueError:
            continue  # not a version of the app
    return sorted(versions, key=lambda version: version.kept_at, reverse=True)


def keep_loaded_versions(folder: Path) -> None:
    """Each file of the folder as it is now, when it is not the last version kept."""
    for file_name in list_file_names():
        if get_file_path(folder, file_name).is_file():
            try:
                keep_version(folder, file_name, VersionReason.LOADED)
            except OSError as error:
                _logger.warning("No version of %s kept in %s: %s", file_name, folder, error)


def keep_version(folder: Path, file_name: str, reason: VersionReason) -> None:
    """The file as it is now.

    Raises:
        OSError: it cannot be read, or its version written.
    """
    content = get_file_path(folder, file_name).read_bytes()
    versions = list_versions(folder, file_name)
    if versions and versions[0].file_path.read_bytes() == content:
        return
    history_folder = _get_history_folder(folder, file_name)
    history_folder.mkdir(parents=True, exist_ok=True)
    # Windows' clock may not move between two quick saves: a version is always dated after the last one
    kept_at = max(datetime.now(), versions[0].kept_at + _TICK) if versions else datetime.now()
    version_path = history_folder / f"{format_file_date(kept_at)}_{reason.value}.toml"
    write_file_atomically(version_path, lambda version_file: version_file.write(content))


def _get_history_folder(folder: Path, file_name: str) -> Path:
    return folder / HISTORY_FOLDER_NAME / file_name
