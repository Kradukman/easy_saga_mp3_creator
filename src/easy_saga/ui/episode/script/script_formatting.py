"""Where a format chosen in the Script tab goes: the selected letters, a character, a setup, or a line type.

- letters inside a line: those letters only;
- a cue (Character line): the first time, the character's name in every cue of the episode; then (and
  always for a cue said with a recording setup, e.g. JEREFA VO) the user is asked: this line only, all
  lines of the character, all lines of its setup, or all Character lines;
- a whole line of another type: the user is asked: this line only, or all lines of that type in this
  episode (the episode's layout is then "modified", until saved as a custom layout).
The episode's rules (`EpisodeFormatting`) are kept here and given to the editor to draw.
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QObject, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from easy_saga.core.episode.script.name_matching import name_key
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.core.episode.script.line_types import is_cue_type
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.text_format import EpisodeFormatting, TextFormat
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups
from easy_saga.ui.episode.script.line_type_presentation import get_type_name
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor

THIS_LINE, ALL_CHARACTER_LINES, ALL_SETUP_LINES, ALL_TYPE_LINES = "this_line", "character", "setup", "type"

# Gives the speakers of an editor element (cue line), as the analysis names them.
SpeakersOfElement = Callable[[int], list[str]]


class ScriptFormatting(QObject):
    """The episode's formatting rules, and the decision of where each new format goes."""

    formatting_changed = Signal()  # the rules changed (draw again, save the episode)

    def __init__(
        self, script_editor: ScriptEditor, list_speakers_of_element: SpeakersOfElement, dialog_parent: QWidget
    ) -> None:
        super().__init__(dialog_parent)
        self._script_editor = script_editor
        self._list_speakers_of_element = list_speakers_of_element
        self._dialog_parent = dialog_parent
        self.formatting = EpisodeFormatting()
        self._layout_character_formats: dict[str, TextFormat] = {}  # the layout's, under the episode's
        self._layout_setup_formats: dict[str, TextFormat] = {}
        self._setup_ids_by_cue_key: dict[str, str] = {}
        self._setup_names_by_id: dict[str, str] = {}

    # ----- State --------------------------------------------------------------

    def set_formatting(self, formatting: EpisodeFormatting) -> None:
        """The rules of a loaded episode (or after an undo)."""
        self.formatting = formatting
        self._draw_rules()

    def set_recording_setups(self, recording_setups: EpisodeRecordingSetups) -> None:
        """Which cues are said with which setup ("JEREFA VO" → VO), to format a setup's cues."""
        self._setup_ids_by_cue_key = {}
        self._setup_names_by_id = {}
        characters_by_id = {character.character_id: character for character in recording_setups.characters}
        for character_id, character_lines in recording_setups.lines_by_character_id.items():
            character = characters_by_id.get(character_id)
            setup_names = {setup.setup_id: setup.name for setup in character.recording_setups} if character else {}
            for character_line in character_lines:
                if character_line.setup_id:
                    self._setup_ids_by_cue_key[name_key(character_line.cue_text)] = character_line.setup_id
                    setup_name = setup_names.get(character_line.setup_id, "")
                    self._setup_names_by_id[character_line.setup_id] = f"{character.name} {setup_name}".strip()
        self._draw_rules()

    def set_layout(self, page_layout: ScriptPageLayout) -> None:
        """The layout's characters' and setups' formats are drawn too (under the episode's own)."""
        self._layout_character_formats = dict(page_layout.character_formats)
        self._layout_setup_formats = dict(page_layout.setup_formats)
        self._draw_rules()

    def clear_formatting(self) -> None:
        """Forget all the episode's rules (saved in its layout)."""
        if self.formatting != EpisodeFormatting():
            self.change_formatting(EpisodeFormatting())

    def reset_type_formats(self) -> None:
        """Forget the episode's changes to the layout (saved as a custom layout, or given up)."""
        if self.formatting.is_layout_modified:
            self.change_formatting(self.formatting.without_type_formats())

    # ----- A new format -------------------------------------------------------

    def apply_text_format(self, text_format: TextFormat) -> None:
        """Send the chosen format where it belongs (asking the user when it could go to several places)."""
        selection_place = self._script_editor.get_selection_place()
        if selection_place is None:
            self._script_editor.apply_user_format(text_format)
            return
        element_index, element_type, is_whole_line = selection_place
        if is_cue_type(element_type):
            self._apply_to_cue(element_index, element_type, text_format)
        elif is_whole_line:
            self._apply_to_whole_line(element_type, text_format)
        else:
            self._script_editor.apply_user_format(text_format)

    def _apply_to_cue(self, element_index: int, cue_type: ScriptElementType, text_format: TextFormat) -> None:
        speaker_name = self._find_selected_speaker(element_index)
        if not speaker_name:
            self._script_editor.apply_user_format(text_format)
            return
        character_key = name_key(speaker_name)
        current_name_format = self._get_character_format(character_key)
        setup_id = self._setup_ids_by_cue_key.get(name_key(self._get_element_text(element_index)), "")
        if current_name_format is None and not setup_id:  # the first format of this character: every cue of theirs
            self.change_formatting(self.formatting.with_character_format(character_key, text_format))
            return
        current_name_format = current_name_format or TextFormat()
        target = ask_format_target(self._dialog_parent, self._list_cue_targets(speaker_name, setup_id))
        if target == THIS_LINE:
            self._script_editor.apply_user_format(text_format)
        elif target == ALL_CHARACTER_LINES:
            self.change_formatting(
                self.formatting.with_character_format(character_key, current_name_format.merged_with(text_format))
            )
        elif target == ALL_SETUP_LINES:
            setup_format = self.formatting.setup_formats.get(setup_id, TextFormat()).merged_with(text_format)
            self.change_formatting(self.formatting.with_setup_format(setup_id, setup_format))
        elif target == ALL_TYPE_LINES:
            self.change_formatting(self.formatting.with_type_format(cue_type, text_format))

    def _apply_to_whole_line(self, element_type: ScriptElementType, text_format: TextFormat) -> None:
        type_name = get_type_name(element_type)
        targets = [
            (THIS_LINE, QCoreApplication.translate("ScriptFormatting", "This line only")),
            (
                ALL_TYPE_LINES,
                QCoreApplication.translate(
                    "ScriptFormatting", "All {0} lines of this episode (changes the layout)"
                ).format(type_name),
            ),
        ]
        target = ask_format_target(self._dialog_parent, targets)
        if target == THIS_LINE:
            self._script_editor.apply_user_format(text_format)
        elif target == ALL_TYPE_LINES:
            self.change_formatting(self.formatting.with_type_format(element_type, text_format))

    def _list_cue_targets(self, speaker_name: str, setup_id: str) -> list[tuple[str, str]]:
        targets = [
            (THIS_LINE, QCoreApplication.translate("ScriptFormatting", "This line only")),
            (
                ALL_CHARACTER_LINES,
                QCoreApplication.translate("ScriptFormatting", "All lines of {0}").format(speaker_name),
            ),
        ]
        if setup_id:
            targets.append(
                (
                    ALL_SETUP_LINES,
                    QCoreApplication.translate("ScriptFormatting", "All lines of {0}").format(
                        self._setup_names_by_id.get(setup_id, "")
                    ),
                )
            )
        targets.append(
            (
                ALL_TYPE_LINES,
                QCoreApplication.translate(
                    "ScriptFormatting", "All Character lines of this episode (changes the layout)"
                ),
            )
        )
        return targets

    def _find_selected_speaker(self, element_index: int) -> str:
        """The speaker whose name is selected in the cue, else its first speaker ("" for none)."""
        speaker_names = self._list_speakers_of_element(element_index)
        selected_text = self._script_editor.textCursor().selectedText().casefold()
        for speaker_name in speaker_names:
            if speaker_name.casefold() in selected_text or selected_text in speaker_name.casefold():
                return speaker_name
        return speaker_names[0] if speaker_names else ""

    def _get_element_text(self, element_index: int) -> str:
        return self._script_editor.get_element_text(element_index)

    def change_formatting(self, formatting: EpisodeFormatting) -> None:
        self.formatting = formatting
        self._draw_rules()
        self.formatting_changed.emit()

    def _get_character_format(self, character_key: str) -> TextFormat | None:
        """The character's format: the layout's with the episode's on top, None when neither has one."""
        layout_format = self._layout_character_formats.get(character_key)
        episode_format = self.formatting.character_formats.get(character_key)
        if layout_format is None:
            return episode_format
        return layout_format.merged_with(episode_format) if episode_format else layout_format

    def get_drawn_name_formats(self) -> tuple[dict[str, TextFormat], dict[str, TextFormat]]:
        """(characters' name formats by normalized name, cue formats by normalized cue text), as drawn."""
        character_formats = _layer_formats(self._layout_character_formats, self.formatting.character_formats)
        setup_formats = _layer_formats(self._layout_setup_formats, self.formatting.setup_formats)
        cue_formats = {
            cue_key: setup_formats[setup_id]
            for cue_key, setup_id in self._setup_ids_by_cue_key.items()
            if setup_id in setup_formats
        }
        return character_formats, cue_formats

    def _draw_rules(self) -> None:
        """The editor draws the characters' names and the setups' cues with their formats (layout's, then episode's)."""
        self._script_editor.set_name_formats(*self.get_drawn_name_formats())


def _layer_formats(
    layout_formats: dict[str, TextFormat], episode_formats: dict[str, TextFormat]
) -> dict[str, TextFormat]:
    layered_formats = dict(layout_formats)
    for key, episode_format in episode_formats.items():
        layered_formats[key] = layered_formats.get(key, TextFormat()).merged_with(episode_format)
    return layered_formats


def ask_format_target(parent: QWidget, targets: list[tuple[str, str]]) -> str | None:
    """Ask where the format goes; the key of the chosen target, None when the user cancels."""
    question_box = QMessageBox(parent)
    question_box.setWindowTitle(QCoreApplication.translate("ScriptFormatting", "Apply the formatting"))
    question_box.setText(QCoreApplication.translate("ScriptFormatting", "Where should this formatting go?"))
    buttons_by_key = {key: question_box.addButton(text, QMessageBox.ButtonRole.AcceptRole) for key, text in targets}
    question_box.addButton(QMessageBox.StandardButton.Cancel)
    question_box.exec()
    clicked_button = question_box.clickedButton()
    return next((key for key, button in buttons_by_key.items() if button is clicked_button), None)
