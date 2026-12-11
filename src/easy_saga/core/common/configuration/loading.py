"""Read the configuration files: the shipped values, then the user's personal ones, then the project's.

A personal or project file holds only the values it changes. A value that cannot be used (an unknown name, a wrong type,
out of its limits) is left out, with a problem to tell; the others are used, and the app always starts. The shipped
files must be whole: a problem there is an error.
"""

import math
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from easy_saga.core.common.configuration.sections import COMPUTER_FILES, Configuration

SHIPPED_FOLDER = Path(__file__).parents[3] / "config"
CONFIGURATION_FOLDER_NAME = "config"  # in the app's data folder, and in a project's folder
FORMAT_VERSION = 1
_VERSION_NAME = "version"

Tables = dict[str, dict[str, Any]]  # table -> name -> value


class ConfigurationError(Exception):
    """A shipped file is damaged or not whole."""


@dataclass(frozen=True)
class ConfigurationProblem:
    """What cannot be used in a file: `place` is "table.name", a table, or "" for the whole file."""

    file_path: Path
    place: str
    expected: str


@dataclass(frozen=True)
class LoadedConfiguration:
    """A configuration as read from its files, with the problems found in them (wrong or missing values)."""

    configuration: Configuration
    problems: tuple[ConfigurationProblem, ...] = ()


@dataclass
class ReadFile:
    """The values of a file that can be used, and its problems."""

    tables: Tables = field(default_factory=dict)
    problems: list[ConfigurationProblem] = field(default_factory=list)


def list_file_names() -> list[str]:
    """The configuration files, without ".toml"."""
    return [section.name for section in fields(Configuration)]


def get_file_path(folder: Path, file_name: str) -> Path:
    """The path of the configuration file `file_name` (rushes, finish) in `folder`."""
    return folder / f"{file_name}.toml"


def load_configuration(
    personal_folder: Path | None = None, project_folder: Path | None = None, shipped_folder: Path = SHIPPED_FOLDER
) -> LoadedConfiguration:
    """Each level changes the values of the one before.

    Raises:
        ConfigurationError: a shipped file is damaged or not whole.
    """
    problems: list[ConfigurationProblem] = []
    file_configurations = {}
    for section in fields(Configuration):
        tables = read_shipped_file(shipped_folder, section.name)
        for folder in _list_changing_folders(section.name, personal_folder, project_folder):
            file_path = get_file_path(folder, section.name)
            if not file_path.is_file():
                continue
            read_file = read_configuration_file(file_path, section.name)
            problems += read_file.problems
            for table_name, values in read_file.tables.items():
                tables[table_name] = tables[table_name] | values
        file_configurations[section.name] = _build_file_configuration(section.type, tables)
    return LoadedConfiguration(Configuration(**file_configurations), tuple(problems))


def read_shipped_file(shipped_folder: Path, file_name: str) -> Tables:
    """Every value of a shipped file.

    Raises:
        ConfigurationError: damaged or not whole.
    """
    file_path = get_file_path(shipped_folder, file_name)
    if not file_path.is_file():
        raise ConfigurationError(f"{file_path} is missing")
    read_file = read_configuration_file(file_path, file_name)
    missing_places = [
        f"{table.name}.{value.name}"
        for table in fields(_get_file_class(file_name))
        for value in fields(table.type)
        if value.name not in read_file.tables.get(table.name, {})
    ]
    if read_file.problems or missing_places:
        raise ConfigurationError(f"{file_path}: {read_file.problems}, missing: {missing_places}")
    return read_file.tables


def read_configuration_file(file_path: Path, file_name: str) -> ReadFile:
    """What can be used in a file (`file_name`: which configuration it is, "rushes")."""
    read_file = ReadFile()

    def add_problem(place: str, expected: str) -> None:
        read_file.problems.append(ConfigurationProblem(file_path, place, expected))

    try:
        content = tomllib.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        add_problem("", str(error))
        return read_file
    version = content.pop(_VERSION_NAME, FORMAT_VERSION)
    if type(version) is not int or version > FORMAT_VERSION:
        add_problem(_VERSION_NAME, f"{FORMAT_VERSION} or less (written by a newer app?)")
        return read_file
    table_classes = {table.name: table.type for table in fields(_get_file_class(file_name))}
    for table_name, values in content.items():
        if table_name not in table_classes or not isinstance(values, dict):
            add_problem(table_name, "one of " + ", ".join(f"[{known_name}]" for known_name in table_classes))
            continue
        known_values = {value.name: value for value in fields(table_classes[table_name])}
        for value_name, value in values.items():
            place = f"{table_name}.{value_name}"
            if value_name not in known_values:
                add_problem(place, "a known name")
                continue
            usable_value, expected = _check_value(value, known_values[value_name])
            if expected:
                add_problem(place, expected)
            else:
                read_file.tables.setdefault(table_name, {})[value_name] = usable_value
    return read_file


def _list_changing_folders(file_name: str, personal_folder: Path | None, project_folder: Path | None) -> list[Path]:
    project_folders = [] if file_name in COMPUTER_FILES else [project_folder]
    return [folder for folder in (personal_folder, *project_folders) if folder is not None]


def _get_file_class(file_name: str) -> type:
    return next(section.type for section in fields(Configuration) if section.name == file_name)


def _build_file_configuration(file_class: type, tables: Tables) -> Any:
    return file_class(**{table.name: table.type(**tables[table.name]) for table in fields(file_class)})


def _check_value(value: object, value_field: Any) -> tuple[Any, str]:
    """(the value to use, "") or (None, what was expected)."""
    smallest, largest = value_field.metadata["smallest"], value_field.metadata["largest"]
    if value_field.type is int:
        is_number, expected = type(value) is int, f"a whole number from {smallest} to {largest}"
    else:
        is_number, expected = type(value) in (int, float), f"a number from {smallest} to {largest}"
    if not is_number or not math.isfinite(value) or not smallest <= value <= largest:
        return None, expected
    return value_field.type(value), ""
