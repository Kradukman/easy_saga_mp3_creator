"""The file read for a Reaper project: the newest of the project and the copies Reaper keeps of it."""

import os

from easy_saga.core.reaper.reaper_project_files import find_newest_project_file, list_project_copies


def _write(path, seconds_ago_from_now_order):
    """A file whose modification time follows `seconds_ago_from_now_order` (bigger: newer)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    os.utime(path, (1_000_000 + seconds_ago_from_now_order, 1_000_000 + seconds_ago_from_now_order))
    return path


def test_the_newest_of_the_project_and_its_copies_is_read(tmp_path):
    project = _write(tmp_path / "Episode 8.rpp", 10)
    beside = _write(tmp_path / "Episode 8.rpp-bak", 5)
    older = _write(tmp_path / "Backups" / "Episode 8-2026-12-05_101500.rpp-bak", 8)
    newer = _write(tmp_path / "Backups" / "Episode 8-2026-12-05_103000.rpp-bak", 20)

    assert set(list_project_copies(project)) == {beside, older, newer}
    assert find_newest_project_file(project) == newer  # an autosave after the last save


def test_another_projects_copies_and_older_copies_are_left_out(tmp_path):
    project = _write(tmp_path / "Tasheman08.rpp", 10)
    _write(tmp_path / "Backups" / "Tasheman08_v4-2026-12-05_103000.rpp-bak", 50)  # another project, starting the same
    _write(tmp_path / "Backups" / "Tasheman08-2026-12-05_090000.rpp-bak", 5)  # older than the saved project

    assert len(list_project_copies(project)) == 1
    assert find_newest_project_file(project) == project
