"""The Reaper projects the app wrote for an episode, remembered so that Edit and Mix ▸ Ongoing can open them again.

Paths are compared by their key (`make_path_key`): a file dialog writes "C:/a.rpp" where Python writes "C:\\a.rpp".
"""

from easy_saga.core.common.path_keys import make_path_key

_REMEMBERED_PROJECT_COUNT = 20


def remember_montage_project(project_paths: tuple[str, ...], project_path: str) -> tuple[str, ...]:
    """The paths with `project_path` first (moved there if it was already in), the oldest dropped past 20."""
    return (project_path, *forget_montage_project(project_paths, project_path))[:_REMEMBERED_PROJECT_COUNT]


def forget_montage_project(project_paths: tuple[str, ...], project_path: str) -> tuple[str, ...]:
    """The paths without `project_path`, however it is written."""
    forgotten_key = make_path_key(project_path)
    return tuple(path for path in project_paths if make_path_key(path) != forgotten_key)


def replace_montage_project(project_paths: tuple[str, ...], old_path: str, new_path: str) -> tuple[str, ...]:
    """The paths with `new_path` in `old_path`'s place (and nowhere else)."""
    old_key = make_path_key(old_path)
    replaced_paths = (new_path if make_path_key(path) == old_key else path for path in project_paths)
    paths_by_key: dict[str, str] = {}
    for path in replaced_paths:
        paths_by_key.setdefault(make_path_key(path), path)  # the first of a file written twice
    return tuple(paths_by_key.values())
