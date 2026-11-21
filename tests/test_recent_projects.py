"""Tests for the recent projects list of File ▸ Open recent."""

from pathlib import Path

from easy_saga.ui.recent_projects import (
    LARGEST_RECENT_PROJECT_COUNT,
    clear_recent_projects,
    get_recent_project_label,
    list_recent_projects,
    remember_recent_project,
)


def _make_project_folder(parent: Path, name: str) -> Path:
    project_folder = parent / f"{name}.esaga"
    project_folder.mkdir(parents=True)
    (project_folder / "project.json").write_text("{}", encoding="utf-8")
    return project_folder


def test_the_last_project_opened_comes_first_and_only_once(tmp_path: Path):
    saga_folder = _make_project_folder(tmp_path, "Saga")
    other_folder = _make_project_folder(tmp_path, "Other")

    remember_recent_project(saga_folder)
    remember_recent_project(other_folder)
    remember_recent_project(saga_folder)

    assert list_recent_projects() == [saga_folder, other_folder]


def test_a_project_folder_that_is_gone_is_forgotten(tmp_path: Path):
    kept_folder = _make_project_folder(tmp_path, "Kept")
    remember_recent_project(tmp_path / "Deleted.esaga")
    remember_recent_project(kept_folder)

    assert list_recent_projects() == [kept_folder]


def test_only_the_newest_projects_are_kept_and_clear_empties_the_list(tmp_path: Path):
    for project_number in range(LARGEST_RECENT_PROJECT_COUNT + 2):
        remember_recent_project(_make_project_folder(tmp_path, f"Saga {project_number}"))

    recent_folders = list_recent_projects()
    assert len(recent_folders) == LARGEST_RECENT_PROJECT_COUNT
    assert recent_folders[0].name == f"Saga {LARGEST_RECENT_PROJECT_COUNT + 1}.esaga"

    clear_recent_projects()
    assert list_recent_projects() == []


def test_two_projects_of_the_same_name_show_their_parent_folder(tmp_path: Path):
    first_folder = _make_project_folder(tmp_path / "Season 1", "Saga")
    second_folder = _make_project_folder(tmp_path / "Season 2", "Saga")
    alone_folder = _make_project_folder(tmp_path, "Alone")
    all_folders = [first_folder, second_folder, alone_folder]

    assert get_recent_project_label(first_folder, all_folders) == "Saga — Season 1"
    assert get_recent_project_label(alone_folder, all_folders) == "Alone"
