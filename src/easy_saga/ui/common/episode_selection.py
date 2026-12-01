"""What is chosen in an episode, shared by its features: one character, one of their dialogs.

The lists write it (`choose_character`, `choose_dialog`) and follow it, wherever they are docked; a character chosen in
Script is chosen in Rushes. Choosing what is already chosen says nothing, so the lists can follow each other.
The chosen dialog is always one of the chosen character. Nothing is guessed when the user's decisions change the
characters: a name that no longer exists (split between several characters) is not replaced.
"""

from PySide6.QtCore import QObject, Signal

from easy_saga.core.episode.rushes.rush_transcript import ClipLink, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialog_at, find_dialog_in_speech


class EpisodeSelection(QObject):
    character_changed = Signal(str)  # the character's name ("": none)
    dialog_changed = Signal(object)  # DialogLine, or None

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.character_name = ""
        self.dialog_line: DialogLine | None = None
        self.dialog_lines: tuple[DialogLine, ...] = ()  # the script's, as last followed

    def choose_character(self, character_name: str) -> None:
        """The chosen dialog stays when this character says it too."""
        if character_name == self.character_name:
            return  # a list showing it again, maybe before the dialogs are followed (a renaming)
        dialog_line = self.dialog_line
        if dialog_line is not None and character_name not in dialog_line.speakers:
            dialog_line = None
        self._choose(character_name, dialog_line)

    def choose_dialog(self, dialog_line: DialogLine | None) -> None:
        """Its first character is chosen too, when the chosen one does not say it."""
        character_name = self.character_name
        if dialog_line is not None and character_name not in dialog_line.speakers:
            character_name = dialog_line.speakers[0]
        self._choose(character_name, dialog_line)

    def choose_dialog_at(self, line_index: int) -> None:
        """The dialog this script line is a part of (none: an indication, a sound…)."""
        self.choose_dialog(find_dialog_at(self.dialog_lines, line_index))

    def has_dialog_at(self, line_indexes: list[int]) -> bool:
        return any(find_dialog_at(self.dialog_lines, line_index) is not None for line_index in line_indexes)

    def choose_dialog_if_any_at(self, line_index: int) -> None:
        """Like `choose_dialog_at`, but a line of no dialog changes nothing (the lists of scenes, sounds…)."""
        dialog_line = find_dialog_at(self.dialog_lines, line_index)
        if dialog_line is not None:
            self.choose_dialog(dialog_line)

    def choose_dialog_of_speech(self, line_index: int, first_line_index: int, last_line_index: int) -> None:
        """The dialog of a line of a speech, its character line and indications included (none: nothing changes)."""
        dialog_line = find_dialog_in_speech(self.dialog_lines, line_index, first_line_index, last_line_index)
        if dialog_line is not None:
            self.choose_dialog(dialog_line)

    # ----- Following the script ---------------------------------------------------------

    def follow_dialogs(self, dialog_lines: tuple[DialogLine, ...]) -> None:
        """The script changed: the chosen dialog is found again (the lines may have moved), else none is chosen."""
        self.dialog_lines = dialog_lines
        if self.dialog_line is None:
            return
        dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
        dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
        chosen_place = ClipLink(self.dialog_line.line_index, self.dialog_line.text)
        line_index = resolve_clip_link(chosen_place, dialog_texts)
        found_dialog = dialogs_by_index[line_index] if line_index is not None else None
        if found_dialog is not None and self.character_name not in found_dialog.speakers:
            found_dialog = None  # given to another character
        self._choose(self.character_name, found_dialog)

    def follow_characters(self, character_names: tuple[str, ...]) -> None:
        """The script's characters now: one that is gone is not chosen any more."""
        if self.character_name and self.character_name not in character_names:
            self._choose("", None)

    def rename_character(self, old_name: str, new_name: str) -> None:
        """Renamed, or merged into the name kept: still chosen, shown once the renamed script is."""
        if self.character_name == old_name:
            self.character_name = new_name

    def _choose(self, character_name: str, dialog_line: DialogLine | None) -> None:
        is_character_changed = character_name != self.character_name
        is_dialog_changed = dialog_line != self.dialog_line
        self.character_name, self.dialog_line = character_name, dialog_line
        if is_character_changed:
            self.character_changed.emit(character_name)
        if is_dialog_changed:
            self.dialog_changed.emit(dialog_line)
