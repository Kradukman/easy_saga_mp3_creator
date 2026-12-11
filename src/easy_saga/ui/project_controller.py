"""The open project: its folder, global characters and layouts, what changed, and saving.

The episodes live in the episode pages (each page holds its episode's state); the
controller gathers them when the project is saved or the characters are updated.
A project that has a folder is saved automatically a few seconds after each change,
and only the changed episodes are rewritten.
"""

import logging
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from easy_saga.core.project.project_characters import (
    CharacterAppearance,
    EpisodeCharacterSummary,
    find_other_character,
    find_project_character,
    find_similar_project_characters,
    list_character_appearances,
    list_highlight_colors,
    list_project_name_knowledge,
    summarize_episodes,
    sync_project_characters,
    with_character_changed,
    with_character_highlight_color,
    with_character_renamed,
    with_similar_characters_dismissed,
)
from easy_saga.core.project.project_actors import (
    with_actor_added,
    with_actor_changed,
    with_actor_removed,
    with_character_actor,
)
from easy_saga.core.project.project_model import Actor, Project, ProjectCharacter
from easy_saga.core.project.project_storage import LoadedProject, ProjectFileError, load_project, save_project
from easy_saga.core.project.recording_setups import (
    CharacterLine,
    SetupSuggestion,
    count_setup_lines,
    list_character_lines,
    list_episode_recording_setups,
    list_lines_of_characters,
    suggest_recording_setups,
    with_marker_added_to_setup,
    with_marker_as_staging,
    with_setup_created,
    with_setup_removed,
    with_setup_renamed,
)
from easy_saga.core.episode.script.character_suggestions import SimilarNamePair
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.ui.common.configuration_files import copy_project_configuration, use_configuration_of
from easy_saga.ui.episode.episode_pages import EpisodePages
from easy_saga.ui.episode.episode_tag_context import ProjectIdentity
from easy_saga.ui.recent_projects import remember_recent_project

LAST_PROJECT_FOLDER_SETTING = "project/last_folder"
_AUTOSAVE_DELAY_MILLISECONDS = 3000
# Characters are recomputed once the user pauses, not on every change.
_CHARACTER_SYNC_DELAY_MILLISECONDS = 300
_logger = logging.getLogger(__name__)


class ProjectController(QObject):
    """Owns the project data that is not in an episode page, and saves the whole project."""

    project_changed = Signal()  # characters, layouts, name or the unsaved state changed
    character_renamed = Signal(str, str)  # (old name, new name): renamed or merged everywhere, can be undone
    autosave_failed = Signal(str)  # error message

    def __init__(self, episode_pages: EpisodePages, default_project_name: str, parent: QObject | None = None) -> None:
        # With the window as parent, its timers stop when the window is deleted (never on deleted pages).
        super().__init__(parent)
        self._episode_pages = episode_pages
        self.project_folder: Path | None = None
        use_configuration_of(None)
        self._project = Project(name=default_project_name)
        self._changed_episode_ids: set[str] = set()
        self._has_unsaved_changes = False
        self._appearances_by_character_id: dict[str, list[CharacterAppearance]] = {}
        self._similar_characters: list[SimilarNamePair] = []
        self._setup_line_counts_by_id: dict[str, dict[str, int]] = {}
        # The episodes as summarized by the last sync (reused to list a character's lines on demand).
        self._summaries: list[EpisodeCharacterSummary] = []
        # The last rename or merge: (old name, new name, project before, project right after), for its undo.
        self._rename_undo_point: tuple[str, str, Project, Project] | None = None
        self._autosave_timer = QTimer(self, singleShot=True, interval=_AUTOSAVE_DELAY_MILLISECONDS)
        self._autosave_timer.timeout.connect(self._autosave)
        self._character_sync_timer = QTimer(self, singleShot=True, interval=_CHARACTER_SYNC_DELAY_MILLISECONDS)
        self._character_sync_timer.timeout.connect(self._sync_characters)
        episode_pages.set_episodes((), ())  # before connecting: a new empty project is not a change
        episode_pages.episode_changed.connect(self._on_episode_changed)
        episode_pages.episodes_changed.connect(self._on_episodes_changed)
        episode_pages.setup_created.connect(self.create_setup)
        episode_pages.marker_added_to_setup.connect(self.add_marker_to_setup)
        episode_pages.marker_staged.connect(self.stage_marker)
        episode_pages.character_color_chosen.connect(self.set_character_highlight_color)
        episode_pages.dictionary_word_added.connect(self.add_dictionary_word)
        episode_pages.reaper_track_kinds_saved.connect(self.add_reaper_track_kinds)
        episode_pages.read_project_identity = lambda: ProjectIdentity(self._project.name, self._project.actors)

    # ----- State --------------------------------------------------------------

    def get_project(self) -> Project:
        """The project as it is now, episodes included (characters as of the last sync)."""
        return replace(self._project, episodes=self._episode_pages.list_episodes())

    def get_project_name(self) -> str:
        """The project's name."""
        return self._project.name

    def get_characters(self) -> tuple[ProjectCharacter, ...]:
        """The project's characters."""
        return self._project.characters

    def get_character_appearances(self) -> dict[str, list[CharacterAppearance]]:
        """For each global character id, the episodes they speak in (as of the last sync)."""
        return self._appearances_by_character_id

    def get_similar_characters(self) -> list[SimilarNamePair]:
        """Global characters that may be the same one (as of the last sync)."""
        return self._similar_characters

    def get_setup_line_counts(self) -> dict[str, dict[str, int]]:
        """For each character with setups: lines per setup id ("" for the normal voice)."""
        return self._setup_line_counts_by_id

    def get_character_details(
        self, character_id: str
    ) -> tuple[ProjectCharacter | None, list[CharacterLine], list[SetupSuggestion]]:
        """A character, all their lines across episodes, and the setups to review (computed on demand)."""
        character = next(
            (character for character in self._project.characters if character.character_id == character_id), None
        )
        if character is None:
            return None, [], []
        character_lines = list_character_lines(self._project, character, self._summaries)
        return character, character_lines, suggest_recording_setups(character, character_lines)

    def create_setup(self, character_id: str, marker: str, setup_name: str) -> None:
        """Create a recording setup for a character, from a marker."""
        self._change_characters(with_setup_created(self._project, character_id, marker, setup_name))

    def add_marker_to_setup(self, character_id: str, marker: str, setup_id: str) -> None:
        """Add a marker to a character's recording setup."""
        self._change_characters(with_marker_added_to_setup(self._project, character_id, setup_id, marker))

    def stage_marker(self, character_id: str, marker: str) -> None:
        """Not a setup: the marker stays staging information."""
        self._change_characters(with_marker_as_staging(self._project, character_id, marker))

    def rename_setup(self, character_id: str, setup_id: str, setup_name: str) -> None:
        """Rename a character's recording setup."""
        self._change_characters(with_setup_renamed(self._project, character_id, setup_id, setup_name))

    def remove_setup(self, character_id: str, setup_id: str) -> None:
        """Remove a character's recording setup."""
        self._change_characters(with_setup_removed(self._project, character_id, setup_id))

    def get_actors(self) -> tuple[Actor, ...]:
        """The project's actors."""
        return self._project.actors

    def add_actor(self, name: str) -> str:
        """A new actor; returns their id (to select them in the Actors page)."""
        changed_project, actor_id = with_actor_added(self._project, name)
        self._project = replace(self._project, actors=changed_project.actors)
        self._mark_project_changed()
        return actor_id

    def change_actor(self, actor: Actor) -> None:
        """Replace an actor by its changed version; the project has unsaved changes."""
        self._project = with_actor_changed(self._project, actor)
        self._mark_project_changed()

    def remove_actor(self, actor_id: str) -> None:
        """Remove an actor; the characters they played are not cast any more."""
        self._change_characters_and_actors(with_actor_removed(self._project, actor_id))

    def set_character_actor(self, character_id: str, actor_id: str) -> None:
        """Cast a character ("" uncasts)."""
        self._change_characters_and_actors(with_character_actor(self._project, character_id, actor_id))

    def get_page_layouts(self) -> tuple[ScriptPageLayout, ...]:
        """The project's page layouts."""
        return self._project.page_layouts

    def has_unsaved_changes(self) -> bool:
        """True when the project changed since it was saved."""
        return self._has_unsaved_changes

    # ----- New, open, save ----------------------------------------------------

    def new_project(self, project_name: str) -> None:
        """An untitled project with one empty episode."""
        self.project_folder = None
        use_configuration_of(None)
        self._show_project(Project(name=project_name))

    def open_project(self, project_folder: Path) -> LoadedProject:
        """Show a saved project; damaged episode files are reported in the result.

        Raises:
            ProjectFileError: the project cannot be opened.
        """
        use_configuration_of(project_folder)  # before its scripts are read
        try:
            loaded_project = load_project(project_folder)
        except ProjectFileError:
            use_configuration_of(self.project_folder)  # the project open until now stays
            raise
        self.project_folder = project_folder
        QSettings().setValue(LAST_PROJECT_FOLDER_SETTING, str(project_folder))
        remember_recent_project(project_folder)
        self._show_project(loaded_project.project)
        return loaded_project

    def save(self, project_folder: Path | None = None) -> None:
        """Save in the project folder (or in a new one: every episode is written there).

        Raises:
            OSError: the folder cannot be written.
        """
        for page_index in range(self._episode_pages.count()):
            self._episode_pages.get_script_tab(page_index).flush_pending_edits()
        is_new_folder = project_folder is not None and project_folder != self.project_folder
        target_folder = project_folder or self.project_folder
        if is_new_folder:
            self._project = replace(self._project, name=project_folder.stem)
        self._sync_characters()
        save_project(target_folder, self.get_project(), None if is_new_folder else self._changed_episode_ids)
        if is_new_folder and self.project_folder is not None:
            copy_project_configuration(self.project_folder, target_folder)
        self.project_folder = target_folder
        QSettings().setValue(LAST_PROJECT_FOLDER_SETTING, str(target_folder))
        remember_recent_project(target_folder)
        self._episode_pages.set_project_folder(target_folder)
        self._changed_episode_ids = set()
        self._has_unsaved_changes = False
        self._autosave_timer.stop()
        self.project_changed.emit()

    # ----- Characters and layouts ---------------------------------------------

    def change_character(self, character_id: str, name: str, description: str) -> None:
        """Rename or describe a global character."""
        self._project = with_character_changed(self._project, character_id, name, description)
        self._mark_project_changed()
        self._sync_characters()

    def set_character_highlight_color(self, script_name: str, color: str) -> None:
        """A character's own highlight color, chosen in a Script navigator ("" for the selection colors)."""
        self._project = with_character_highlight_color(self.get_project(), script_name, color)
        self._mark_project_changed()
        self._send_highlight_colors(script_name)

    def rename_character(self, old_name: str, new_name: str) -> None:
        """Rename a character everywhere: every episode's cue lines and the global character (merged into the
        character already called `new_name`, if there is one)."""
        self._episode_pages.flush_pending_edits()
        project = self.get_project()
        renamed_character = find_project_character(project.characters, old_name)
        # The global character's other names (a merged "Joey") are the same character: their cues are renamed too.
        other_old_names = (renamed_character.name, *renamed_character.script_names) if renamed_character else ()
        self._project = with_character_renamed(project, old_name, new_name)
        self._episode_pages.rename_character(old_name, new_name, other_old_names)
        self._mark_project_changed()
        self._sync_characters()
        self._rename_undo_point = (old_name, new_name, project, self.get_project())
        self.character_renamed.emit(old_name, new_name)

    def get_undoable_rename(self) -> tuple[str, str] | None:
        """(old name, new name) of the last rename or merge, if nothing changed since (else None)."""
        if self._rename_undo_point is None:
            return None
        old_name, new_name, _project_before, project_after = self._rename_undo_point
        self._episode_pages.flush_pending_edits()
        return (old_name, new_name) if self.get_project() == project_after else None

    def undo_rename(self) -> bool:
        """Put every episode and the characters back as they were before the last rename or merge.

        Refused (False) when anything changed since: undoing would also lose that change.
        """
        if self.get_undoable_rename() is None:
            return False
        _old_name, _new_name, project_before, _project_after = self._rename_undo_point
        self._rename_undo_point = None
        shown_episode_index = self._episode_pages.currentIndex()
        self._project = project_before
        self._episode_pages.set_episodes(project_before.episodes, project_before.page_layouts)
        self._episode_pages.setCurrentIndex(shown_episode_index)
        self._changed_episode_ids = {episode.episode_id for episode in project_before.episodes}
        self._mark_project_changed()
        self._sync_characters()
        return True

    def find_other_character_name(self, old_name: str, new_name: str) -> str:
        """The name of the other character already called `new_name` ("" if none): renaming would merge them."""
        other_character = find_other_character(self.get_project(), old_name, new_name)
        return other_character.name if other_character is not None else ""

    def merge_characters(self, kept_character_id: str, merged_character_id: str) -> None:
        """Two global characters are the same one: the merged one is renamed to the kept one everywhere,
        so its cues are rewritten in every script (setups, description, color and actor are merged)."""
        characters_by_id = {character.character_id: character for character in self._project.characters}
        kept_character = characters_by_id.get(kept_character_id)
        merged_character = characters_by_id.get(merged_character_id)
        if kept_character is not None and merged_character is not None and kept_character is not merged_character:
            self.rename_character(merged_character.name, kept_character.name)

    def dismiss_similar_characters(self, first_name: str, second_name: str) -> None:
        """Two characters are different: no episode or tab proposes them again."""
        self._project = with_similar_characters_dismissed(self._project, first_name, second_name)
        self._mark_project_changed()
        self._sync_characters()

    def merge_characters_named(self, merged_name: str, kept_name: str) -> None:
        """A "Same character" answer of the Characters tab, which speaks in names."""
        characters_by_name = {character.name: character for character in self._project.characters}
        if merged_name in characters_by_name and kept_name in characters_by_name:
            self.merge_characters(
                characters_by_name[kept_name].character_id, characters_by_name[merged_name].character_id
            )

    def set_page_layouts(self, page_layouts: tuple[ScriptPageLayout, ...]) -> None:
        """The user's own layouts, saved in the project and offered in every episode."""
        self._project = replace(self._project, page_layouts=page_layouts)
        self._episode_pages.set_custom_layouts(page_layouts)
        self._mark_project_changed()

    def add_dictionary_word(self, word: str) -> None:
        """A word the spelling check accepts in every episode (saved in the project)."""
        if word in self._project.dictionary_words:
            return
        self._project = replace(self._project, dictionary_words=(*self._project.dictionary_words, word))
        self._episode_pages.set_dictionary_words(self._project.dictionary_words)
        self._mark_project_changed()

    def add_reaper_track_kinds(self, track_kinds: tuple[tuple[str, str], ...]) -> None:
        """Kinds of Reaper tracks (by name) recognized in every episode when tidying (saved in the project)."""
        kinds_by_key = dict(self._project.reaper_track_kinds) | dict(track_kinds)
        self._project = replace(self._project, reaper_track_kinds=tuple(kinds_by_key.items()))
        self._episode_pages.set_reaper_track_kinds(self._project.reaper_track_kinds)
        self._mark_project_changed()

    # ----- Changes ------------------------------------------------------------

    def _show_project(self, project: Project) -> None:
        self._autosave_timer.stop()
        self._rename_undo_point = None
        self._project = project
        self._episode_pages.set_dictionary_words(project.dictionary_words)
        self._episode_pages.set_project_folder(self.project_folder)
        self._episode_pages.set_reaper_track_kinds(project.reaper_track_kinds)
        self._episode_pages.set_episodes(project.episodes, project.page_layouts)
        self._changed_episode_ids = set()
        self._has_unsaved_changes = False
        self._sync_characters()
        self.project_changed.emit()

    def _change_characters(self, changed_project: Project) -> None:
        """Keep the changed characters (setups…), save later, and refresh what depends on them."""
        self._project = replace(self._project, characters=changed_project.characters)
        self._mark_project_changed()
        self._sync_characters()

    def _change_characters_and_actors(self, changed_project: Project) -> None:
        self._project = replace(self._project, characters=changed_project.characters, actors=changed_project.actors)
        self._mark_project_changed()
        self._character_sync_timer.start()  # the casting reaches the episodes (their rushes' linking)

    def _on_episode_changed(self, episode_id: str) -> None:
        self._changed_episode_ids.add(episode_id)
        self._mark_project_changed()
        self._character_sync_timer.start()

    def _on_episodes_changed(self) -> None:
        self._mark_project_changed()
        self._character_sync_timer.start()

    def _mark_project_changed(self) -> None:
        self._has_unsaved_changes = True
        if self.project_folder is not None:
            self._autosave_timer.start()
        self.project_changed.emit()

    def _sync_characters(self) -> None:
        """Global characters, their episodes and the name suggestions of every episode, from one pass over the episodes.

        The scripts are analyzed already: only the user's decisions are applied again, which is quick.
        """
        self._character_sync_timer.stop()
        project = self.get_project()
        summaries = summarize_episodes(project)
        self._summaries = summaries
        synced_project = sync_project_characters(project, summaries)
        self._project = replace(self._project, characters=synced_project.characters)
        self._appearances_by_character_id = list_character_appearances(synced_project, summaries)
        self._similar_characters = find_similar_project_characters(
            synced_project, self._appearances_by_character_id, summaries
        )
        # Every character's lines, once: setup counts of the Characters tab, and each episode's setups.
        lines_by_character_id = list_lines_of_characters(synced_project, synced_project.characters, summaries)
        self._setup_line_counts_by_id = {
            character.character_id: count_setup_lines(lines_by_character_id[character.character_id])
            for character in synced_project.characters
            if character.recording_setups
        }
        self._episode_pages.set_recording_setups(list_episode_recording_setups(synced_project, lines_by_character_id))
        self._episode_pages.set_project_name_knowledge(list_project_name_knowledge(synced_project, summaries))
        self._send_highlight_colors()
        self.project_changed.emit()

    def _send_highlight_colors(self, new_script_name: str = "") -> None:
        """Every episode gets the own highlight color of each name its script uses.

        `new_script_name` is a name just colored, maybe typed after the last sync of the characters.
        """
        script_names = {
            character_name for summary in self._summaries for character_name in summary.corrected_script.character_names
        }
        if new_script_name:
            script_names.add(new_script_name)
        self._episode_pages.set_highlight_own_colors(list_highlight_colors(self._project, tuple(script_names)))

    def _autosave(self) -> None:
        if self.project_folder is None or not self._has_unsaved_changes:
            return
        try:
            self.save()
        except OSError as error:
            _logger.warning("Autosave of %s failed: %s", self.project_folder, error)
            self.autosave_failed.emit(str(error))
