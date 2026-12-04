"""The shared list of an episode's characters and their recording setups (Script ▸ Characters, Edit and Mix ▸
Characters)."""

from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_model import ProjectCharacter, RecordingSetup
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups
from easy_saga.ui.common.character_setup_list import CharacterSetupList

JOE = ProjectCharacter("c1", "Joe", recording_setups=(RecordingSetup("s1", "Phone", ("phone",)),))
STATS = [CharacterStats("Ann", 2, 10, "SCENE 1"), CharacterStats("Joe", 5, 20, "SCENE 1")]


def _line(setup_id: str, first_line_index: int) -> CharacterLine:
    return CharacterLine(
        "e1", "Episode 1", first_line_index, first_line_index + 1, "JOE", "Hi there.", (), (), setup_id
    )


SETUPS = EpisodeRecordingSetups((JOE,), {"c1": (_line("", 1), _line("s1", 3), _line("s1", 5))})


def _build_list(qtbot) -> CharacterSetupList:
    characters_list = CharacterSetupList()
    qtbot.addWidget(characters_list)
    characters_list.show_characters(STATS, SETUPS)
    return characters_list


def _shown_rows(characters_list: CharacterSetupList) -> list[tuple]:
    proxy_model = characters_list.proxy_model
    rows = []
    for row in range(proxy_model.rowCount()):
        character_index = proxy_model.index(row, 0)
        setup_names = [
            proxy_model.index(setup_row, 0, character_index).data()
            for setup_row in range(proxy_model.rowCount(character_index))
        ]
        rows.append((character_index.data(), setup_names))
    return rows


def test_the_most_talkative_first_with_their_setups_under_them(qtbot):
    characters_list = _build_list(qtbot)

    assert _shown_rows(characters_list) == [("Joe", ["Phone", "(normal voice)"]), ("Ann", [])]  # Phone: 2 lines


def test_choosing_a_setup_row_tells_its_character_and_setup(qtbot):
    characters_list = _build_list(qtbot)
    chosen = []
    characters_list.chosen_changed.connect(lambda name, setup_id: chosen.append((name, setup_id)))

    characters_list.choose("Joe", "s1")
    characters_list.choose("Ann")

    assert chosen == [("Joe", "s1"), ("Ann", None)]
    assert characters_list.get_chosen() == ("Ann", None)


def test_the_search_keeps_a_character_with_its_setups_and_the_chosen_row(qtbot):
    characters_list = _build_list(qtbot)
    characters_list.choose("Joe", "s1")

    characters_list.search_field.setText("jo")

    assert _shown_rows(characters_list) == [("Joe", ["Phone", "(normal voice)"])]
    assert characters_list.get_chosen() == ("Joe", "s1")


def test_a_chosen_character_hidden_by_the_search_is_no_longer_chosen(qtbot):
    characters_list = _build_list(qtbot)
    characters_list.choose("Ann")
    chosen = []
    characters_list.chosen_changed.connect(lambda name, setup_id: chosen.append((name, setup_id)))

    characters_list.search_field.setText("jo")

    assert chosen == [("", None)]
