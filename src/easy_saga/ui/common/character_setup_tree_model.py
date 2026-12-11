"""An episode's characters as a two-level tree: each character, then its recording setups.

Columns: Character, Lines, Words, First scene. A character with recording setups (from the project's Characters tab)
has child rows: "(normal voice)" and one row per setup, with the lines and words of that setup in this episode.
Shown by Script ▸ Characters (which adds renaming and drags: `character_stats_model.py`) and Edit and Mix ▸ Characters,
through `character_setup_list.py`. `build_setup_rows_by_name` gives the setup rows from the project's setups.
"""

from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication, QModelIndex, Qt

from easy_saga.core.episode.script.script_overview import CharacterStats
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.recording_setups import CharacterLine, EpisodeRecordingSetups
from easy_saga.ui.common.two_level_tree_model import ModelIndex, TwoLevelTreeModel

COLUMN_COUNT = 4
NAME_COLUMN, LINES_COLUMN, WORDS_COLUMN, FIRST_SCENE_COLUMN = range(COLUMN_COUNT)
NORMAL_VOICE_SETUP_ID = ""  # the setup row of the character's normal voice


@dataclass(frozen=True)
class SetupRowStats:
    """One setup of a character in this episode ("" setup id for the normal voice)."""

    setup_id: str
    setup_name: str
    line_count: int
    word_count: int


class CharacterSetupTreeModel(TwoLevelTreeModel):
    """Rows of CharacterStats (name, lines, words, first scene), with setup child rows."""

    def __init__(self) -> None:
        super().__init__()
        self._character_stats: list[CharacterStats] = []
        self._setup_rows_by_name: dict[str, list[SetupRowStats]] = {}
        self.normal_voice_title = ""

    def set_character_stats(
        self, character_stats: list[CharacterStats], setup_rows_by_name: dict[str, list[SetupRowStats]]
    ) -> None:
        """Replace all rows; `setup_rows_by_name` gives the setup rows of the characters that have setups."""
        self.beginResetModel()
        self._character_stats = character_stats
        self._setup_rows_by_name = setup_rows_by_name
        self.endResetModel()

    def get_character_name(self, row: int) -> str:
        """Return the character shown on a top-level row of this model."""
        return self._character_stats[row].name

    def get_character_name_at(self, index: ModelIndex) -> str:
        """The character of a character row or of one of its setup rows."""
        return self._character_stats[self.get_top_row(index)].name

    def get_setup_id_at(self, index: ModelIndex) -> str | None:
        """The setup id of a setup row ("" for the normal voice), None for a character row."""
        if not index.isValid() or self.is_top_row(index):
            return None
        return self._get_setup_rows(self.get_top_row(index))[index.row()].setup_id

    def count_top_rows(self) -> int:
        return len(self._character_stats)

    def count_child_rows(self, top_row: int) -> int:
        return len(self._get_setup_rows(top_row))

    def columnCount(self, parent: ModelIndex = QModelIndex()) -> int:
        return COLUMN_COUNT

    def data(self, index: ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if not self.is_top_row(index):
            setup_row = self._get_setup_rows(self.get_top_row(index))[index.row()]
            setup_name = setup_row.setup_name or self.normal_voice_title
            return (setup_name, setup_row.line_count, setup_row.word_count, "")[index.column()]
        character_stats = self._character_stats[index.row()]
        # Numbers stay int so that sorting is numeric (10 after 9).
        return (
            character_stats.name,
            character_stats.spoken_line_count,
            character_stats.word_count,
            character_stats.first_scene_title,
        )[index.column()]

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if orientation != Qt.Orientation.Horizontal or role != Qt.ItemDataRole.DisplayRole:
            return None
        # Named context: the subclasses (Script's model) show the same translated titles.
        titles = (
            QCoreApplication.translate("CharacterSetupTreeModel", "Character"),
            QCoreApplication.translate("CharacterSetupTreeModel", "Lines"),
            QCoreApplication.translate("CharacterSetupTreeModel", "Words"),
            QCoreApplication.translate("CharacterSetupTreeModel", "First scene"),
        )
        return titles[section]

    def _get_setup_rows(self, character_row: int) -> list[SetupRowStats]:
        return self._setup_rows_by_name.get(self._character_stats[character_row].name, [])


def build_setup_rows_by_name(
    character_stats: list[CharacterStats], recording_setups: EpisodeRecordingSetups
) -> dict[str, list[SetupRowStats]]:
    """For each speaking name whose project character has setups: normal voice, then each setup."""
    setup_rows_by_name = {}
    for stats in character_stats:
        character = find_project_character(recording_setups.characters, stats.name)
        if character is None or not character.recording_setups:
            continue
        character_lines = recording_setups.lines_by_character_id.get(character.character_id, ())
        setups = ((NORMAL_VOICE_SETUP_ID, ""), *((setup.setup_id, setup.name) for setup in character.recording_setups))
        setup_rows_by_name[stats.name] = [
            _build_setup_row(setup_id, setup_name, character_lines) for setup_id, setup_name in setups
        ]
    return setup_rows_by_name


def _build_setup_row(setup_id: str, setup_name: str, character_lines: tuple[CharacterLine, ...]) -> SetupRowStats:
    """Lines and words of one setup ("" = normal voice) in this episode."""
    setup_lines = [character_line for character_line in character_lines if character_line.setup_id == setup_id]
    word_count = sum(len(character_line.dialog_text.split()) for character_line in setup_lines)
    return SetupRowStats(setup_id, setup_name, len(setup_lines), word_count)
