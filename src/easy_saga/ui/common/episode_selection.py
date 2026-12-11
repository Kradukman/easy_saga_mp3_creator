"""What is chosen in an episode, shared by its features: one character, and lines: dialogs and sounds
(one or several).

The lists and the script's text write it and follow it, wherever they are docked; a character chosen in Script is chosen
in Rushes. Choosing what is already chosen says nothing, so the lists can follow each other.
What leads depends on where the user chose last (`focus`): in the characters tabs, the character, then its dialogs; in
the script, the dialogs, whoever says them (`character_name` is then one of them, for the lists of characters).
Nothing is guessed when the user's decisions change the characters: a name that no longer exists (split between several
characters) is not replaced.
"""

from collections.abc import Iterable
from enum import Enum

from PySide6.QtCore import QObject, Signal

from easy_saga.core.episode.rushes.rush_transcript import ClipLink, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialogs_at
from easy_saga.core.episode.script.line_anchor import find_anchored_index
from easy_saga.core.episode.sound_design.sound_cues import SoundCue


class SelectionFocus(Enum):
    """What was chosen last: a character or dialogs."""

    CHARACTER = "character"
    DIALOG = "dialog"


ScriptSoundLine = DialogLine | SoundCue  # a line of the script with sounds: takes, or sounds of the library


class EpisodeSelection(QObject):
    """What is chosen in an episode, shared by its features: one character and some lines."""

    character_changed = Signal(str)  # the character's name ("": none)
    dialogs_changed = Signal(tuple)  # DialogLines, in script order; or what leads changed
    cues_changed = Signal(tuple)  # SoundCues, in script order
    lines_changed = Signal(tuple)  # the dialogs and sound cues chosen last, in script order

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.character_name = ""
        self.dialogs: tuple[DialogLine, ...] = ()
        self.cues: tuple[SoundCue, ...] = ()
        self.lines: tuple[ScriptSoundLine, ...] = ()
        self.focus = SelectionFocus.CHARACTER
        self.dialog_lines: tuple[DialogLine, ...] = ()  # the script's, as last followed
        self.sound_cues: tuple[SoundCue, ...] = ()  # the script's, as last followed

    @property
    def dialog_line(self) -> DialogLine | None:
        """The chosen dialog, when there is only one."""
        return self.dialogs[0] if len(self.dialogs) == 1 else None

    @property
    def do_dialogs_lead(self) -> bool:
        """The chosen dialogs alone are to be shown: chosen in the script, or several of a character."""
        return len(self.dialogs) > 1 or (self.focus is SelectionFocus.DIALOG and bool(self.dialogs))

    def choose_character(self, character_name: str) -> None:
        """Its dialogs are to choose next; one dialog already chosen stays when this character says it too."""
        dialog_line = self.dialog_line
        is_dialog_kept = dialog_line is not None and character_name in dialog_line.speakers
        self._choose(character_name, (dialog_line,) if is_dialog_kept else (), SelectionFocus.CHARACTER)

    def choose_dialogs(self, dialogs: Iterable[DialogLine], focus: SelectionFocus) -> None:
        """Their first character is chosen too, when the chosen one says none of them."""
        dialogs = tuple(dialogs)
        self._choose(self._find_character_of(dialogs), dialogs, focus)

    def choose_lines(self, dialogs: Iterable[DialogLine], cues: Iterable[SoundCue]) -> None:
        """Lines of the script, dialogs and sounds. Sounds alone leave the character and the dialogs as they are;
        dialogs alone, the sounds."""
        dialogs, cues = tuple(dialogs), tuple(cues)
        if dialogs:
            self._choose(self._find_character_of(dialogs), dialogs, SelectionFocus.DIALOG, cues)
        elif cues:
            self._choose(self.character_name, self.dialogs, self.focus, cues, are_dialogs_listed=False)

    def find_dialogs_at(self, line_indexes: Iterable[int]) -> tuple[DialogLine, ...]:
        """The dialogs these script lines are a part of."""
        return find_dialogs_at(self.dialog_lines, line_indexes)

    def find_cues_at(self, line_indexes: Iterable[int]) -> tuple[SoundCue, ...]:
        """The episode's sound cues on those lines."""
        line_indexes = set(line_indexes)
        return tuple(sound_cue for sound_cue in self.sound_cues if sound_cue.line_index in line_indexes)

    # ----- Following the script ---------------------------------------------------------

    def follow_dialogs(self, dialog_lines: tuple[DialogLine, ...]) -> None:
        """The script changed: the chosen dialogs are found again (the lines may have moved), the others left."""
        self.dialog_lines = dialog_lines
        dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
        dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
        found_indexes = {
            resolve_clip_link(ClipLink(dialog_line.line_index, dialog_line.text), dialog_texts)
            for dialog_line in self.dialogs
        }
        found = tuple(dialog_line for dialog_line in dialog_lines if dialog_line.line_index in found_indexes)
        if self.focus is SelectionFocus.CHARACTER:  # not those given to another character
            found = tuple(dialog_line for dialog_line in found if self.character_name in dialog_line.speakers)
        self._follow(self._find_character_of(found), found, self.cues)

    def follow_cues(self, sound_cues: tuple[SoundCue, ...]) -> None:
        """The script changed: the chosen sounds are found again, the others left."""
        self.sound_cues = sound_cues
        found_again = {_find_cue(cue, sound_cues) for cue in self.cues}
        found = tuple(cue for cue in sound_cues if cue in found_again)
        self._follow(self.character_name, self.dialogs, found)

    def follow_characters(self, character_names: tuple[str, ...]) -> None:
        """The script's characters now: one that is gone is not chosen any more."""
        if self.character_name and self.character_name not in character_names:
            self._follow("", (), self.cues)

    def rename_character(self, old_name: str, new_name: str) -> None:
        """Renamed, or merged into the name kept: still chosen, shown once the renamed script is."""
        if self.character_name == old_name:
            self.character_name = new_name

    def _find_character_of(self, dialogs: tuple[DialogLine, ...]) -> str:
        speakers = [speaker for dialog_line in dialogs for speaker in dialog_line.speakers]
        return self.character_name if not speakers or self.character_name in speakers else speakers[0]

    def _choose(
        self,
        character_name: str,
        dialogs: tuple[DialogLine, ...],
        focus: SelectionFocus,
        cues: tuple[SoundCue, ...] = (),
        are_dialogs_listed: bool = True,
    ) -> None:
        """`cues`: the sounds chosen with them (none: the sounds chosen before stay, out of the lines)."""
        lines = _sort_lines(dialogs if are_dialogs_listed else (), cues)
        self._set(character_name, dialogs, cues or self.cues, lines, focus)

    def _follow(self, character_name: str, dialogs: tuple[DialogLine, ...], cues: tuple[SoundCue, ...]) -> None:
        """The same choice in a script that changed: the lines listed are of the same kinds."""
        listed_dialogs = dialogs if any(isinstance(line, DialogLine) for line in self.lines) else ()
        listed_cues = cues if any(isinstance(line, SoundCue) for line in self.lines) else ()
        self._set(character_name, dialogs, cues, _sort_lines(listed_dialogs, listed_cues), self.focus)

    def _set(
        self,
        character_name: str,
        dialogs: tuple[DialogLine, ...],
        cues: tuple[SoundCue, ...],
        lines: tuple[ScriptSoundLine, ...],
        focus: SelectionFocus,
    ) -> None:
        is_character_changed = character_name != self.character_name
        are_dialogs_changed = (dialogs, focus) != (self.dialogs, self.focus)
        are_cues_changed, are_lines_changed = cues != self.cues, lines != self.lines
        self.character_name, self.dialogs, self.cues = character_name, dialogs, cues
        self.lines, self.focus = lines, focus
        if is_character_changed:
            self.character_changed.emit(character_name)
        if are_dialogs_changed:
            self.dialogs_changed.emit(dialogs)
        if are_cues_changed:
            self.cues_changed.emit(cues)
        if are_lines_changed:
            self.lines_changed.emit(lines)


def _sort_lines(dialogs: tuple[DialogLine, ...], cues: tuple[SoundCue, ...]) -> tuple[ScriptSoundLine, ...]:
    """In script order; a dialog before the sounds inside it."""
    return tuple(sorted((*dialogs, *cues), key=lambda line: (line.line_index, isinstance(line, SoundCue))))


def _find_cue(sound_cue: SoundCue, sound_cues: tuple[SoundCue, ...]) -> SoundCue | None:
    """The sound now: the same text on its line, else on the nearest one; else the sound of its line (rewritten)."""
    cues_by_index = {cue.line_index: cue for cue in sound_cues if cue.text == sound_cue.text}
    texts_by_index = dict.fromkeys(cues_by_index, sound_cue.text)
    found_index = find_anchored_index(sound_cue.line_index, sound_cue.text, texts_by_index)
    if found_index is not None:
        return cues_by_index[found_index]
    return next((cue for cue in sound_cues if cue.line_index == sound_cue.line_index), None)
