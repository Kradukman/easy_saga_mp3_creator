"""Where this computer's and the project's configuration files are, and putting them to use."""

import logging
import shutil
from pathlib import Path

from easy_saga.core.common.configuration.active import set_configuration
from easy_saga.core.common.configuration.history import keep_loaded_versions
from easy_saga.core.common.configuration.loading import (
    CONFIGURATION_FOLDER_NAME,
    LoadedConfiguration,
    load_configuration,
)
from easy_saga.ui.common.app_folders import get_app_data_folder

_logger = logging.getLogger(__name__)


def get_personal_configuration_folder() -> Path:
    """The user's own configuration files, used by every project without its own."""
    return get_app_data_folder() / CONFIGURATION_FOLDER_NAME


def get_project_configuration_folder(project_folder: Path) -> Path:
    """A project's configuration files, in its folder."""
    return project_folder / CONFIGURATION_FOLDER_NAME


def use_configuration_of(project_folder: Path | None) -> LoadedConfiguration:
    """The values of this project from now on (None: no project folder, the personal ones); their versions are kept."""
    personal_folder = get_personal_configuration_folder()
    configuration_folder = get_project_configuration_folder(project_folder) if project_folder is not None else None
    for folder in (personal_folder, configuration_folder):
        if folder is not None:
            keep_loaded_versions(folder)
    loaded = load_configuration(personal_folder, configuration_folder)
    for problem in loaded.problems:
        _logger.warning("%s, %s: expected %s", problem.file_path, problem.place, problem.expected)
    set_configuration(loaded.configuration)
    return loaded


def copy_project_configuration(project_folder: Path, new_project_folder: Path) -> None:
    """A project saved under another name: its configuration files, and their versions.

    Raises:
        OSError: they cannot be copied.
    """
    configuration_folder = get_project_configuration_folder(project_folder)
    if configuration_folder.is_dir():
        shutil.copytree(configuration_folder, get_project_configuration_folder(new_project_folder), dirs_exist_ok=True)
