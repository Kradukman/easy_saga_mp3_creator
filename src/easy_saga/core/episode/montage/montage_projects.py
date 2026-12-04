"""The Reaper projects the app wrote for an episode, remembered so that Edit and Mix ▸ Ongoing can open them again."""

_REMEMBERED_PROJECT_COUNT = 20


def remember_montage_project(project_paths: tuple[str, ...], project_path: str) -> tuple[str, ...]:
    """The paths with `project_path` first (moved there if it was already in), the oldest dropped past 20."""
    other_paths = tuple(path for path in project_paths if path != project_path)
    return (project_path, *other_paths)[:_REMEMBERED_PROJECT_COUNT]


def forget_montage_project(project_paths: tuple[str, ...], project_path: str) -> tuple[str, ...]:
    """The paths without `project_path`."""
    return tuple(path for path in project_paths if path != project_path)


def replace_montage_project(project_paths: tuple[str, ...], old_path: str, new_path: str) -> tuple[str, ...]:
    """The paths with `new_path` in `old_path`'s place (and nowhere else)."""
    return tuple(dict.fromkeys(new_path if path == old_path else path for path in project_paths))
