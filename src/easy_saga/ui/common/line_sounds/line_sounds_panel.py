"""The chosen script lines, in script order, each with its players (`line_section.py`).

A few at a time: a player costs about 6 ms, and a whole script may be selected (Show more lines). A section stays when
its line is chosen still, also when the script moved it: what plays goes on.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QScrollArea, QVBoxLayout, QWidget

from easy_saga.ui.common.audio_block import AudioBlock
from easy_saga.ui.common.episode_selection import ScriptSoundLine
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.line_sounds.line_section import LineSection
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M

PLAYERS_PER_STEP = 20
LINES_PER_STEP = 60


class LineSoundsPanel(QScrollArea):
    """The chosen script lines in script order, each with its players."""

    def __init__(self) -> None:
        super().__init__()
        self.sources: list[LineSoundsSource] = []
        self.sections: list[LineSection] = []
        self._lines: list[ScriptSoundLine] = []
        self._told_lines: set[ScriptSoundLine] = set()  # the sources know these are shown
        self.hint_label = build_hint_label()
        self.more_button = QPushButton()
        self.more_button.clicked.connect(self._on_more_clicked)
        column = QWidget()
        self._column_layout = QVBoxLayout(column)
        self._column_layout.setSpacing(SPACING_M)
        self._column_layout.addWidget(self.hint_label)
        self._column_layout.addWidget(self.more_button)
        self._column_layout.addStretch()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(column)
        self.retranslate()
        follow_changes(self, on_language_change=self._on_language_changed)

    @property
    def players(self) -> list[AudioBlock]:
        """Every player of the panel, section by section."""
        return [player for section in self.sections for player in section.players]

    def show_lines(self, lines: tuple[ScriptSoundLine, ...]) -> None:
        """Replace the lines shown; the same number of lines as before stays shown when they are the same."""
        self._lines = [line for line in lines if self._find_source(line) is not None]
        kept_sections = self._take_sections_of(self._lines)
        shown_count = len(self.sections) if len(kept_sections) == len(self.sections) else 0
        for section in self.sections:
            if section not in kept_sections.values():
                section.release()
                section.hide()
                section.deleteLater()
        self.sections = []
        while len(self.sections) < min(shown_count, len(self._lines)):
            self._show_next_lines(kept_sections)
        if not self.sections:
            self._show_next_lines(kept_sections)
        for section in kept_sections.values():  # further than the first step
            if section not in self.sections:
                section.release()
                section.hide()
                section.deleteLater()
        self.retranslate()
        self._tell_lines_shown()

    def refresh(self) -> None:
        """The sounds of the lines shown, as they are now."""
        for section in self.sections:
            section.refresh(self._is_alone())
        self.retranslate()

    def retranslate(self) -> None:
        self.setAccessibleName(self.tr("Takes and sounds of the chosen lines"))
        self.hint_label.setText(self.tr("Choose a line in the script or in a list: its takes or its sounds are here"))
        self.hint_label.setVisible(not self._lines)
        hidden_count = len(self._lines) - len(self.sections)
        self.more_button.setText(self.tr("Show more lines ({0})").format(hidden_count))
        self.more_button.setVisible(hidden_count > 0)

    def _on_language_changed(self) -> None:
        self.refresh()

    def _is_alone(self) -> bool:
        return len(self._lines) == 1

    def _find_source(self, line: ScriptSoundLine) -> LineSoundsSource | None:
        return next((source for source in self.sources if source.has_sounds_for(line)), None)

    def _take_sections_of(self, lines: list[ScriptSoundLine]) -> dict[ScriptSoundLine, LineSection]:
        """The sections shown of these lines: the same line, else (moved by the script) one of the same text."""
        wanted_lines = set(lines)
        kept_sections = {section.line: section for section in self.sections if section.line in wanted_lines}
        moved_sections = {
            (type(section.line), section.line.text): section
            for section in self.sections
            if section.line not in kept_sections
        }
        for line in lines:
            if not moved_sections:
                break
            if line not in kept_sections:
                section = moved_sections.pop((type(line), line.text), None)
                if section is not None:
                    kept_sections[line] = section
        return kept_sections

    def _show_next_lines(self, kept_sections: dict[ScriptSoundLine, LineSection] | None = None) -> None:
        """The next lines, with all their players, until there are enough."""
        first_line, player_count = len(self.sections), 0
        while (
            len(self.sections) < len(self._lines)
            and player_count < PLAYERS_PER_STEP
            and len(self.sections) - first_line < LINES_PER_STEP
        ):
            line = self._lines[len(self.sections)]
            section = (kept_sections or {}).get(line) or LineSection(self._find_source(line), line)
            section.line = line
            self.sections.append(section)
            self._column_layout.insertWidget(len(self.sections), section, 1 if self._is_alone() else 0)
            section.refresh(self._is_alone())
            section.show()
            player_count += len(section.players)

    def _on_more_clicked(self) -> None:
        self._show_next_lines()
        self.retranslate()
        self._tell_lines_shown()

    def _tell_lines_shown(self) -> None:
        """Once all are built: a source may then change their sounds."""
        new_sections = [section for section in self.sections if section.line not in self._told_lines]
        self._told_lines = {section.line for section in self.sections}
        for section in new_sections:
            section.source.on_shown(section.line)
