"""One script line of the area: a folding section with its players, and what its source adds above and below."""

from collections.abc import Hashable

from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.audio_block import AudioBlock
from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.episode_selection import ScriptSoundLine
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource
from easy_saga.ui.common.theme.spacing import SPACING_M


class LineSection(QWidget):
    """One script line of the line sounds area: a folding section with its players."""

    def __init__(self, source: LineSoundsSource, line: ScriptSoundLine) -> None:
        super().__init__()
        self.source = source
        self.line = line
        self._players_by_key: dict[Hashable, AudioBlock] = {}
        self.empty_label = build_hint_label()
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(SPACING_M)
        self._players_layout = QVBoxLayout()
        self._players_layout.setSpacing(SPACING_M)
        self.top = source.build_top(self)
        if self.top is not None:
            content_layout.addWidget(self.top)
        content_layout.addWidget(self.empty_label)
        content_layout.addLayout(self._players_layout)
        self._folding = CollapsibleSection(content)
        self.header_button = self._folding.header_button
        self.bottom = source.build_bottom(self)
        section_layout = QVBoxLayout(self)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(SPACING_M)
        section_layout.addWidget(self._folding)
        if self.bottom is not None:
            section_layout.addWidget(self.bottom)
        section_layout.addStretch()

    @property
    def players(self) -> list[AudioBlock]:
        """The section's players, in order."""
        return list(self._players_by_key.values())

    def refresh(self, is_alone: bool) -> None:
        """The line's sounds as they are now; the players of those already listed stay."""
        previous_players, self._players_by_key = self._players_by_key, {}
        for sound in self.source.list_sounds(self.line):
            key = self.source.get_player_key(sound)
            player = previous_players.get(key)
            if player is None or not self.source.update_player(player, self, sound):
                player = self.source.build_player(self, sound)
            else:
                del previous_players[key]
            if player is not None:
                self._players_by_key[key] = player
        for gone_player in previous_players.values():
            self._discard(gone_player)
        for index, player in enumerate(self.players):
            if self._players_layout.indexOf(player) != index:
                self._players_layout.insertWidget(index, player)
        empty_text = "" if self._players_by_key else self.source.get_empty_text(self.line)
        self.empty_label.setText(empty_text)
        self.empty_label.setVisible(bool(empty_text))
        self._folding.set_title(self.source.get_title(self.line, len(self._players_by_key)))
        for part in (self.top, self.bottom):
            if part is not None:
                part.show_line(self.line, is_alone)

    def release(self) -> None:
        """Before it goes: its players stop."""
        for player in self.players:
            self._discard(player)
        self._players_by_key = {}

    def _discard(self, player: AudioBlock) -> None:
        player.release()
        self._players_layout.removeWidget(player)
        player.hide()
        player.deleteLater()
