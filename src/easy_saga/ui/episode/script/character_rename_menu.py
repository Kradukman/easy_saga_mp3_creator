"""Right-click actions about characters, for the script area and the list tabs of the Script feature.

- "Rename Tyfus…": rename the character everywhere (all its lines, all episodes);
- "Re-assign to ▸": give only the chosen cue lines (the lines picked with Shift-click in the script, or
  the rows selected in a list) to an existing character, or to a new one ("New character…", at the bottom).
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu


def add_character_rename_actions(
    context_menu: QMenu,
    speaker_names: list[str],
    cue_line_count: int,
    proposed_names: tuple[str, ...],
    on_rename_character: Callable[[str], None],
    on_new_character: Callable[[], None],
    on_reassign_lines: Callable[[str], None],
    on_export_character: Callable[[str], None] | None = None,
) -> None:
    """Add the actions; nothing when there is no speaker and no cue line.

    Args:
        speaker_names: Characters of the clicked line or rows ("Rename X…" for each).
        cue_line_count: How many cue lines "Re-assign to" would change.
        proposed_names: Names offered in "Re-assign to" (the episode's, then the other episodes'), before
            "New character…".
    """
    if not speaker_names and not cue_line_count:
        return
    context_menu.addSeparator()
    for speaker_name in speaker_names:
        rename_text = QCoreApplication.translate("CharacterRenameMenu", "Rename {0}…").format(speaker_name)
        context_menu.addAction(rename_text, lambda name=speaker_name: on_rename_character(name))
        if on_export_character is not None:
            export_text = QCoreApplication.translate("CharacterRenameMenu", "Export the lines of {0}…").format(
                speaker_name
            )
            context_menu.addAction(export_text, lambda name=speaker_name: on_export_character(name))
    if not cue_line_count:
        return
    reassign_text = QCoreApplication.translate("CharacterRenameMenu", "Re-assign to ({0})").format(cue_line_count)
    reassign_menu = context_menu.addMenu(reassign_text)
    for proposed_name in proposed_names:
        reassign_menu.addAction(proposed_name, lambda name=proposed_name: on_reassign_lines(name))
    reassign_menu.addSeparator()
    reassign_menu.addAction(QCoreApplication.translate("CharacterRenameMenu", "New character…"), on_new_character)
