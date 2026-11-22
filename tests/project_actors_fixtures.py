"""Fixtures of test_project_actors.py, shared with the test files its tests moved to (not tests)."""

from easy_saga.core.project.project_model import Project, ProjectCharacter


def _build_project() -> Project:
    characters = (
        ProjectCharacter("ch_1", "Jerefa"),
        ProjectCharacter("ch_2", "Olrich"),
        ProjectCharacter("ch_3", "Zarbi"),
    )
    return Project(name="Saga", characters=characters)
