"""The left column of the Sound design tab: the episode's sound cues as a tree, Scene ▸ Ambiance ▸ sound.

Scenes in bold, ambiances in italic (the place line in force, or "No ambiance"), each with its number of sounds; a
sound shows how many of the library's sounds proposed for it are to use ("2/3").
"Search scene, ambiance or sound" keeps a scene or an ambiance when one of its sounds matches. A click on a sound
chooses it (`sound_chosen`); a double-click on any row asks for its line in the script (`script_line_requested`).
Cmd/Ctrl+C copies the current cell.
"""

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QFont, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QTreeView, QVBoxLayout

from easy_saga.core.episode.sound_design.sound_cues import AmbianceSounds, SceneSounds, SoundCue
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.layout_helpers import stack_vertically
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField, SearchProxyModel
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior

TEXT_COLUMN, COUNT_COLUMN = range(2)
_SOUND_ROLE = Qt.ItemDataRole.UserRole + 1  # the SoundCue of a sound row
_LINE_ROLE = Qt.ItemDataRole.UserRole + 2  # the script line of any row (None: no line, e.g. "No ambiance")


class SoundCueTree(DockableArea):
    """The episode's sound cues as a tree: Scene ▸ Ambiance ▸ sound."""

    sound_chosen = Signal(object)  # SoundCue, or None (nothing chosen, or the chosen sound is gone)
    sound_clicked = Signal(object)  # SoundCue, also when it is the chosen one already
    script_line_requested = Signal(int)  # a row double-clicked: show this line in the script

    def __init__(self) -> None:
        super().__init__("sounds.cues")
        self._scene_sounds: list[SceneSounds] = []
        self._sound_counts: dict[SoundCue, str] = {}  # the sounds to use of the proposed ones ("2/3")
        self.chosen_sound: SoundCue | None = None
        self.search_field = SearchField()
        self.cue_model = QStandardItemModel(0, 2, self)
        self.proxy_model = SearchProxyModel(self, TEXT_COLUMN, is_recursive=True)  # a parent stays when a row matches
        self.proxy_model.setSourceModel(self.cue_model)
        self.cue_view = QTreeView()
        self.cue_view.setModel(self.proxy_model)
        self.cue_view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        attach_table_behavior(self.cue_view)
        self.cue_view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)  # the script's order
        self.cue_view.setSortingEnabled(False)
        self.search_field.textChanged.connect(self._on_search_changed)
        self.cue_view.selectionModel().currentRowChanged.connect(self._on_current_row_changed)
        self.cue_view.clicked.connect(self._on_row_clicked)
        self.cue_view.doubleClicked.connect(self._on_row_double_clicked)
        tree_layout = QVBoxLayout(self.area_body)
        tree_layout.setContentsMargins(0, 0, 0, 0)
        tree_layout.addWidget(stack_vertically(self.search_field, self.cue_view))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_scene_sounds(self, scene_sounds: list[SceneSounds]) -> None:
        """Show these scenes; the chosen sound stays chosen when it is still there (same line)."""
        self._scene_sounds = scene_sounds
        chosen_sound = self.chosen_sound
        self.cue_model.removeRows(0, self.cue_model.rowCount())
        for scene in scene_sounds:
            self.cue_model.appendRow(self._build_scene_row(scene))
        self.cue_view.expandAll()
        self._choose_sound_row(self._find_sound_again(chosen_sound))

    def set_sound_counts(self, sound_counts: dict[SoundCue, str]) -> None:
        """What each sound row's count column says ("2/3": two of the three proposed sounds to use)."""
        self._sound_counts = dict(sound_counts)
        for scene_row in range(self.cue_model.rowCount()):
            scene_item = self.cue_model.item(scene_row, TEXT_COLUMN)
            for ambiance_row in range(scene_item.rowCount()):
                ambiance_item = scene_item.child(ambiance_row, TEXT_COLUMN)
                for sound_row in range(ambiance_item.rowCount()):
                    sound_cue = ambiance_item.child(sound_row, TEXT_COLUMN).data(_SOUND_ROLE)
                    ambiance_item.child(sound_row, COUNT_COLUMN).setText(self._sound_counts.get(sound_cue, ""))

    def list_shown_texts(self) -> list[str]:
        """The texts of the rows shown (filtered), depth first: what the user sees, for tests."""
        texts = []

        def add_rows(parent_index: QModelIndex) -> None:
            for row in range(self.proxy_model.rowCount(parent_index)):
                row_index = self.proxy_model.index(row, TEXT_COLUMN, parent_index)
                texts.append(row_index.data())
                add_rows(row_index)

        add_rows(QModelIndex())
        return texts

    def choose_sound_at_line(self, line_index: int) -> None:
        """Choose the sound cue of that script line."""
        self._choose_sound_row(self._find_sound_index(lambda sound_cue: sound_cue.line_index == line_index))

    def choose_sound(self, sound_cue: SoundCue) -> None:
        """Select this sound's row (a row the search hides cannot be: nothing changes)."""
        if sound_cue != self.chosen_sound:
            sound_index = self._find_sound_index(lambda other_cue: other_cue == sound_cue)
            if sound_index is not None and self.proxy_model.mapFromSource(sound_index).isValid():
                self._choose_sound_row(sound_index)

    def retranslate(self) -> None:
        self.search_field.setPlaceholderText(self.tr("Search scene, ambiance or sound"))
        self.cue_view.setAccessibleName(self.tr("Sounds of the script"))
        self.cue_model.setHorizontalHeaderLabels([self.tr("Scene, ambiance, sound"), self.tr("Sounds")])
        if self._scene_sounds:
            self.show_scene_sounds(self._scene_sounds)  # the "No ambiance" / untitled rows in the new language

    def _build_scene_row(self, scene: SceneSounds) -> list[QStandardItem]:
        title = scene.scene_title or self.tr("Before the first scene")
        scene_item = _build_item(title, scene.scene_line_index, is_bold=True)
        for ambiance in scene.ambiances:
            scene_item.appendRow(self._build_ambiance_row(ambiance))
        return [scene_item, _build_count_item(scene.count_sounds())]

    def _build_ambiance_row(self, ambiance: AmbianceSounds) -> list[QStandardItem]:
        ambiance_item = _build_item(ambiance.place_text or self.tr("No ambiance"), ambiance.place_line_index)
        ambiance_font = ambiance_item.font()
        ambiance_font.setItalic(True)
        ambiance_item.setFont(ambiance_font)
        for sound_cue in ambiance.sounds:
            sound_item = _build_item(sound_cue.text, sound_cue.line_index)
            sound_item.setData(sound_cue, _SOUND_ROLE)
            sound_item.setToolTip(", ".join(sound_cue.english_words))
            count_item = _build_count_item(0)
            count_item.setText(self._sound_counts.get(sound_cue, ""))
            count_item.setToolTip(self.tr("Sounds to use / sounds proposed"))
            ambiance_item.appendRow([sound_item, count_item])
        return [ambiance_item, _build_count_item(len(ambiance.sounds))]

    def _choose_sound_row(self, sound_index: QModelIndex | None) -> None:
        """Select the sound row (None: the sound is gone)."""
        if sound_index is None:
            self.cue_view.clearSelection()
            self._set_chosen_sound(None)
            return
        self.cue_view.setCurrentIndex(self.proxy_model.mapFromSource(sound_index))

    def _find_sound_again(self, sound_cue: SoundCue | None) -> QModelIndex | None:
        """The row of this sound in the script as it is now: the same line and text, else the same line."""
        if sound_cue is None:
            return None
        place = (sound_cue.line_index, sound_cue.text)
        found_index = self._find_sound_index(lambda other_cue: (other_cue.line_index, other_cue.text) == place)
        if found_index is not None:
            return found_index
        return self._find_sound_index(lambda other_cue: other_cue.line_index == sound_cue.line_index)

    def _find_sound_index(self, is_wanted: Callable[[SoundCue], bool]) -> QModelIndex | None:
        for scene_row in range(self.cue_model.rowCount()):
            scene_item = self.cue_model.item(scene_row, TEXT_COLUMN)
            for ambiance_row in range(scene_item.rowCount()):
                ambiance_item = scene_item.child(ambiance_row, TEXT_COLUMN)
                for sound_row in range(ambiance_item.rowCount()):
                    sound_item = ambiance_item.child(sound_row, TEXT_COLUMN)
                    if is_wanted(sound_item.data(_SOUND_ROLE)):
                        return sound_item.index()
        return None

    def _on_current_row_changed(self, current_index: QModelIndex, _previous_index: QModelIndex) -> None:
        sound_cue = current_index.siblingAtColumn(TEXT_COLUMN).data(_SOUND_ROLE) if current_index.isValid() else None
        self._set_chosen_sound(sound_cue)

    def _set_chosen_sound(self, sound_cue: SoundCue | None) -> None:
        if sound_cue != self.chosen_sound:
            self.chosen_sound = sound_cue
            self.sound_chosen.emit(sound_cue)

    def _on_row_clicked(self, row_index: QModelIndex) -> None:
        sound_cue = row_index.siblingAtColumn(TEXT_COLUMN).data(_SOUND_ROLE)
        if sound_cue is not None:
            self.sound_clicked.emit(sound_cue)

    def _on_row_double_clicked(self, row_index: QModelIndex) -> None:
        line_index = row_index.siblingAtColumn(TEXT_COLUMN).data(_LINE_ROLE)
        if line_index is not None:
            self.script_line_requested.emit(line_index)

    def _on_search_changed(self, search_text: str) -> None:
        self.proxy_model.set_search_text(search_text)
        self.cue_view.expandAll()


def _build_item(text: str, line_index: int | None, is_bold: bool = False) -> QStandardItem:
    item = QStandardItem(text)
    item.setData(line_index, _LINE_ROLE)
    if is_bold:
        bold_font = QFont(item.font())
        bold_font.setBold(True)
        item.setFont(bold_font)
    return item


def _build_count_item(count: int) -> QStandardItem:
    count_item = QStandardItem(str(count))
    count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return count_item
