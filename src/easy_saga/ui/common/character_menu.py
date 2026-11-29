"""Right-click actions about characters, the same in every menu that offers them (the script area, the list tabs,
Script ▸ Characters, the navigator, Project ▸ Characters): `add_character_actions`.

- "Rename Tyfus…": rename the character everywhere (all its lines, all episodes);
- "Tyfus is the same character as ▸": merge it into another character (the window asks once, then merges everywhere);
- "Re-assign to ▸": give only the chosen cue lines (the lines picked with Shift-click in the script, or
  the rows selected in a list) to an existing character, or to a new one ("New character…", at the bottom).
"""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu

from easy_saga.core.episode.script.name_matching import name_key


def add_character_rename_actions(
    context_menu: QMenu,
    speaker_names: list[str],
    cue_line_count: int,
    proposed_names: tuple[str, ...],
    on_rename_character: Callable[[str], None],
    on_new_character: Callable[[], None],
    on_reassign_lines: Callable[[str], None],
    on_export_character: Callable[[str], None] | None = None,
    on_merge_character: Callable[[str, str], None] | None = None,
) -> None:
    """Add the actions; nothing when there is no speaker and no cue line.

    Args:
        speaker_names: Characters of the clicked line or rows ("Rename X…" for each).
        cue_line_count: How many cue lines "Re-assign to" would change.
        proposed_names: Names offered in "Re-assign to" (the episode's, then the other episodes'), before
            "New character…"; also the names offered in "X is the same character as".
        on_merge_character: Called with (merged name, kept name).
    """
    if not speaker_names and not cue_line_count:
        return
    context_menu.addSeparator()
    for speaker_name in speaker_names:
        add_character_actions(
            context_menu, speaker_name, proposed_names, on_rename_character, on_merge_character, on_export_character
        )
    if not cue_line_count:
        return
    reassign_text = QCoreApplication.translate("CharacterRenameMenu", "Re-assign to ({0})").format(cue_line_count)
    reassign_menu = context_menu.addMenu(reassign_text)
    for proposed_name in proposed_names:
        reassign_menu.addAction(proposed_name, lambda name=proposed_name: on_reassign_lines(name))
    reassign_menu.addSeparator()
    reassign_menu.addAction(QCoreApplication.translate("CharacterRenameMenu", "New character…"), on_new_character)


def add_character_actions(
    context_menu: QMenu,
    character_name: str,
    other_names: tuple[str, ...],
    on_rename_character: Callable[[str], None],
    on_merge_character: Callable[[str, str], None] | None = None,
    on_export_character: Callable[[str], None] | None = None,
) -> None:
    """One character's actions, worded the same in every menu: "Rename X…", "X is the same character as ▸",
    "Export the lines of X…" (merge and export only when the caller can do them)."""
    rename_text = QCoreApplication.translate("CharacterRenameMenu", "Rename {0}…").format(character_name)
    context_menu.addAction(rename_text, lambda: on_rename_character(character_name))
    if on_merge_character is not None:
        add_same_character_menu(context_menu, character_name, other_names, on_merge_character)
    if on_export_character is not None:
        export_text = QCoreApplication.translate("CharacterRenameMenu", "Export the lines of {0}…").format(
            character_name
        )
        context_menu.addAction(export_text, lambda: on_export_character(character_name))


def add_same_character_menu(
    context_menu: QMenu,
    character_name: str,
    other_names: tuple[str, ...],
    on_merge_character: Callable[[str, str], None],
) -> None:
    """Add "X is the same character as ▸ name…" (nothing when no other name is known).

    Args:
        other_names: Names to offer; the character's own name is left out.
        on_merge_character: Called with (merged name = `character_name`, kept name = the chosen one).
    """
    kept_names = [name for name in other_names if name_key(name) != name_key(character_name)]
    if not kept_names:
        return
    same_character_text = QCoreApplication.translate("CharacterRenameMenu", "{0} is the same character as").format(
        character_name
    )
    same_character_menu = context_menu.addMenu(same_character_text)
    for kept_name in kept_names:
        same_character_menu.addAction(kept_name, lambda name=kept_name: on_merge_character(character_name, name))
