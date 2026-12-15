"""The Reaper projects remembered for an episode: the latest first, no repeats, at most 20."""

from easy_saga.core.episode.montage.montage_projects import (
    forget_montage_project,
    remember_montage_project,
    replace_montage_project,
)


def test_a_project_written_again_moves_first_and_the_oldest_go_past_twenty():
    paths = remember_montage_project(("/a.rpp", "/b.rpp"), "/b.rpp")
    assert paths == ("/b.rpp", "/a.rpp")

    for number in range(25):
        paths = remember_montage_project(paths, f"/{number}.rpp")
    assert len(paths) == 20 and paths[0] == "/24.rpp"


def test_a_project_is_forgotten():
    assert forget_montage_project(("/a.rpp", "/b.rpp"), "/a.rpp") == ("/b.rpp",)


def test_a_project_found_again_keeps_its_place():
    paths = ("/a.rpp", "/b.rpp", "/c.rpp")
    assert replace_montage_project(paths, "/b.rpp", "/moved/b.rpp") == ("/a.rpp", "/moved/b.rpp", "/c.rpp")
    assert replace_montage_project(paths, "/b.rpp", "/c.rpp") == ("/a.rpp", "/c.rpp")  # no repeat


def test_a_project_is_found_however_its_path_is_written():
    """A file dialog and Python may write one path two ways ("C:/a.rpp", "C:\\a.rpp" on Windows)."""
    paths = ("/a.rpp", "/old//b.rpp")
    assert forget_montage_project(paths, "/old/./b.rpp") == ("/a.rpp",)
    assert remember_montage_project(paths, "/old/b.rpp") == ("/old/b.rpp", "/a.rpp")
    assert replace_montage_project(paths, "/old/b.rpp", "/new/b.rpp") == ("/a.rpp", "/new/b.rpp")
