"""Where the sounds of one kind of script line come from: the parent class of every source.

The area (`line_sounds_area.py`) asks its sources; each feature gives its own (the takes: Rushes; the sounds of the
library: Sound design). A new kind of line with sounds is a new source.
"""

from collections.abc import Hashable
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from easy_saga.ui.common.audio_block import AudioBlock
from easy_saga.ui.common.episode_selection import ScriptSoundLine

if TYPE_CHECKING:
    from easy_saga.ui.common.line_sounds.line_section import LineSection


class SectionPart(QWidget):
    """What a source adds above or below the players of a line."""

    def show_line(self, line: ScriptSoundLine, is_alone: bool) -> None:
        """`is_alone`: the only line shown."""
        raise NotImplementedError


class LineSoundsSource(QObject):
    """Where the sounds of one kind of script line come from; every source inherits it."""

    changed = Signal()  # the sounds of some lines: the sections show theirs again

    def has_sounds_for(self, line: ScriptSoundLine) -> bool:
        """The line is of this source's kind."""
        raise NotImplementedError

    def list_sounds(self, line: ScriptSoundLine) -> list[Hashable]:
        """The keys of the line's sounds, in the order shown."""
        raise NotImplementedError

    def get_player_key(self, sound: Hashable) -> Hashable:
        """A player is kept (it goes on playing) while its key is listed."""
        raise NotImplementedError

    def build_player(self, section: "LineSection", sound: Hashable) -> AudioBlock | None:
        """None: the audio is not there. The line may move: read `section.line` when the user acts."""
        raise NotImplementedError

    def update_player(self, player: AudioBlock, section: "LineSection", sound: Hashable) -> bool:
        """Show the sound as it is now; False when the player must be built again."""
        raise NotImplementedError

    def get_title(self, line: ScriptSoundLine, player_count: int) -> str:
        """The title of the line's section."""
        raise NotImplementedError

    def get_empty_text(self, line: ScriptSoundLine) -> str:
        """Said when the line has no player ("": nothing)."""
        return ""

    def build_top(self, section: "LineSection") -> SectionPart | None:
        """What the source shows above the line's players (None: nothing)."""
        return None

    def build_bottom(self, section: "LineSection") -> SectionPart | None:
        """What the source shows below the line's players (None: nothing)."""
        return None

    def on_shown(self, line: ScriptSoundLine) -> None:
        """The line has just been shown (its sounds may be looked for)."""
