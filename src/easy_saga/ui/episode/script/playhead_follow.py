"""Script ▸ Script follows Reaper's playhead: the lines Reaper plays are highlighted while it plays.

Shown only while Settings ▸ Reaper's "Follow the script with Reaper's playhead" is on. A bar above the script:
- which Reaper project to follow: the episode's projects (those written from Montage) or Browse… (remembered with the
  episode, `followed_project_changed`);
- a message when nothing comes from Reaper (its OSC is not set up, or the port is taken): a click asks for Settings ▸
  Reaper (`reaper_settings_requested`); or when no project is chosen.
The project is read when chosen and again each time Reaper saves it or writes a copy (a watcher on the file and on its
Backups folder: Reaper replaces the file, so the watch is set again); the newest of the project and its copies is read
(`core/reaper/reaper_project_files.py`: with Reaper's autosave on, the user's moves are seen before they save). Its
heard clips are linked to the script's dialogs once per reading (`core/episode/script/playhead_lines.py`); at each
playhead time from Reaper (`ui/common/reaper/reaper_osc_listener.py`) the dialog played, or the directions and notes
between two dialogs, get the setting's color in the editor and the read view, and stay in view unless the user scrolled
or typed in the last seconds.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QWidget

from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import (
    DialogLine,
    find_dialogs_at,
    find_dialogs_of_speeches,
    list_dialog_lines,
)
from easy_saga.core.episode.script.character_highlight import HighlightRange
from easy_saga.core.episode.script.playhead_lines import (
    DialogClip,
    find_playhead_lines,
    list_between_line_indexes,
    map_dialog_clips,
)
from easy_saga.core.reaper.reaper_project_clips import list_heard_clips
from easy_saga.core.reaper.reaper_project_files import REAPER_BACKUPS_FOLDER, find_newest_project_file
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project
from easy_saga.ui.common.reaper.reaper_file_filter import get_reaper_project_filter
from easy_saga.ui.common.reaper.reaper_osc_listener import get_osc_listener
from easy_saga.ui.common.reaper.reaper_settings import (
    get_reaper_settings_notifier,
    read_is_playhead_followed,
    read_playhead_color,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.text_view_selections import keep_block_in_view
from easy_saga.ui.common.theme.style_state import set_text_role

_USER_PAUSE_SECONDS = 3.0  # the view does not scroll on its own this long after the user scrolled or typed
_REREAD_DELAY_MS = 300  # Reaper writes a saved project in steps: read it a moment after the last change
_BROWSE = "browse"


def attach_playhead_follow(script_tab: "QWidget") -> "PlayheadFollow":
    """The Script tab's follower, its bar placed above the script, below the toolbars."""
    playhead_follow = PlayheadFollow(script_tab)
    script_page_layout = script_tab.script_page.layout()
    script_page_layout.insertWidget(script_page_layout.indexOf(script_tab.navigator_splitter), playhead_follow.bar)
    return playhead_follow


class PlayheadFollow(QObject):
    """The Follow Reaper bar of Script ▸ Script, and the highlight of the lines Reaper plays."""

    followed_project_changed = Signal()  # the episode is to save
    reaper_settings_requested = Signal()

    def __init__(self, script_tab: "QWidget") -> None:
        super().__init__(script_tab)
        self._tab = script_tab
        self.followed_path = ""
        self._read_project_paths: Callable[[], tuple[str, ...]] = tuple
        self._read_transcripts: Callable[[], tuple[RushTranscript, ...]] = tuple
        self._dialog_clips: list[DialogClip] = []
        self._script_lines: _ScriptLines | None = None  # the script's dialogs and between lines, until it changes
        self._last_user_move = 0.0
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(lambda _path: self._reread_timer.start())
        self._watcher.directoryChanged.connect(lambda _path: self._reread_timer.start())  # a copy in Backups
        self._reread_timer = QTimer(self)
        self._reread_timer.setSingleShot(True)
        self._reread_timer.setInterval(_REREAD_DELAY_MS)
        self._reread_timer.timeout.connect(self.read_project)
        self._build_bar()
        listener = get_osc_listener()
        listener.time_changed.connect(self.show_time)
        listener.receiving_changed.connect(self._show_message)
        get_reaper_settings_notifier().changed.connect(self.apply_setting)
        script_tab.episode_changed.connect(self._on_script_changed)
        for script_view in (script_tab.script_editor, script_tab.script_text_view):
            script_view.verticalScrollBar().sliderMoved.connect(self._note_user_move)
            script_view.textChanged.connect(lambda view=script_view: self._note_typing(view))
        self.retranslate()
        follow_changes(self.bar, on_language_change=self.retranslate)
        self.apply_setting()

    def set_sources(
        self,
        followed_path: str,
        read_project_paths: Callable[[], tuple[str, ...]],
        read_transcripts: Callable[[], tuple[RushTranscript, ...]],
    ) -> None:
        """What the episode gives: the project followed so far, its Reaper projects, its rushes' transcripts."""
        self.followed_path = followed_path
        self._read_project_paths = read_project_paths
        self._read_transcripts = read_transcripts
        self.apply_setting()

    def apply_setting(self) -> None:
        """Following on: the bar shows and the project is read; off: no bar, no highlight."""
        is_followed = read_is_playhead_followed()
        self.bar.setVisible(is_followed)
        get_osc_listener().follow_setting()
        if is_followed:
            self._show_projects()
            self.read_project()
        else:
            self._dialog_clips = []
            self._show_lines([])
        self._show_message()

    def read_project(self) -> None:
        """Read the followed project (again) and link its heard clips to the script's dialogs."""
        watched_paths = [*self._watcher.files(), *self._watcher.directories()]
        if watched_paths:
            self._watcher.removePaths(watched_paths)
        project_path = Path(self.followed_path) if self.followed_path else None
        if project_path is None or not project_path.is_file():
            self._dialog_clips = []
            self._show_message()
            return
        # Again each time: Reaper replaces the file when it saves, and writes its copies in its Backups folder.
        self._watcher.addPath(str(project_path))
        backups_folder = project_path.parent / REAPER_BACKUPS_FOLDER
        if backups_folder.is_dir():
            self._watcher.addPath(str(backups_folder))
        read_path = find_newest_project_file(project_path)
        try:
            project = read_reaper_project(read_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            self._dialog_clips = []
            return
        read_time = datetime.fromtimestamp(read_path.stat().st_mtime).strftime("%H:%M:%S")
        self.project_combo.setToolTip(self.tr("Read: {0} ({1})").format(read_path.name, read_time))
        dialog_lines = self._get_script_lines().dialog_lines
        clips = list_heard_clips(project, project_path.parent)  # a rush named alone is in the project's folder
        self._dialog_clips = map_dialog_clips(clips, self._read_transcripts(), dialog_lines)
        self._show_message()

    def show_time(self, seconds: float) -> None:
        """Reaper's playhead is here: highlight the lines it plays (or those between two dialogs)."""
        if not read_is_playhead_followed() or not self._dialog_clips:
            return
        script_lines = self._get_script_lines()
        playhead_lines = find_playhead_lines(
            self._dialog_clips,
            seconds,
            script_lines.dialog_lines,
            script_lines.between_line_indexes,
            script_lines.count,
        )
        self._show_lines(list(playhead_lines.line_indexes))

    def add_go_to_dialog_action(self, menu: QMenu, line_index: int) -> None:
        """Right-click ▸ Go to the dialog in Reaper: Reaper's playhead to the earliest heard clip of the dialog holding
        that line; disabled, saying why, without a project, outside a dialog, or for a dialog no clip plays."""
        go_action = menu.addAction(self.tr("Go to the dialog in Reaper"))
        menu.setToolTipsVisible(True)
        dialog_lines = self._get_script_lines().dialog_lines
        # The dialog's own lines, else the dialog of the speech the line is in (its character's line, an indication).
        dialogs = find_dialogs_at(dialog_lines, [line_index]) or find_dialogs_of_speeches(
            dialog_lines, [line_index], self._tab.state.get_line_lookup().find_speech_at
        )
        if self.followed_path and not self._dialog_clips:
            self.read_project()  # following may be off: the project is read for the menu
        clip = self._find_first_clip(dialogs[0]) if dialogs else None
        if not self.followed_path:
            reason = self.tr("Choose the Reaper project to follow, in the bar above the script")
        elif not dialogs:
            reason = self.tr("Not a dialog")
        elif clip is None:
            reason = self.tr("This dialog has no heard clip in the Reaper project")
        else:
            go_action.triggered.connect(lambda: get_osc_listener().send_playhead(clip.position))
            return
        go_action.setEnabled(False)
        go_action.setToolTip(reason)

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Follow Reaper:"))
        self.message_button.setToolTip(self.tr("Open Settings ▸ Reaper"))
        self._show_projects()
        self._show_message()

    # ----- Inside ------------------------------------------------------------------------

    def _build_bar(self) -> None:
        self.bar = QWidget()
        self.title_label = QLabel()
        self.project_combo = QComboBox()
        self.title_label.setBuddy(self.project_combo)  # "Follow Reaper:" is said as the list's name
        self.project_combo.activated.connect(self._on_project_chosen)
        self.message_button = QPushButton()
        self.message_button.setFlat(True)
        set_text_role(self.message_button, "muted")
        self.message_button.clicked.connect(self._on_message_clicked)
        bar_layout = QHBoxLayout(self.bar)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        bar_layout.addWidget(self.title_label)
        bar_layout.addWidget(self.project_combo)
        bar_layout.addWidget(self.message_button)
        bar_layout.addStretch(1)

    def _show_projects(self) -> None:
        """The episode's projects (the followed one first if it is not among them), then Browse…."""
        project_paths = list(self._read_project_paths())
        if self.followed_path and self.followed_path not in project_paths:
            project_paths.insert(0, self.followed_path)
        with QSignalBlocker(self.project_combo):
            self.project_combo.clear()
            if not self.followed_path:
                self.project_combo.addItem(self.tr("Choose the project…"), "")
            for project_path in project_paths:
                self.project_combo.addItem(Path(project_path).name, project_path)
                self.project_combo.setItemData(
                    self.project_combo.count() - 1, project_path, Qt.ItemDataRole.ToolTipRole
                )
            self.project_combo.addItem(self.tr("Browse…"), _BROWSE)
            self.project_combo.setCurrentIndex(max(0, self.project_combo.findData(self.followed_path)))

    def _on_project_chosen(self, item_index: int) -> None:
        chosen = self.project_combo.itemData(item_index)
        if chosen == _BROWSE:
            chosen, _selected_filter = QFileDialog.getOpenFileName(
                self.bar, self.tr("Reaper project to follow"), self.followed_path, get_reaper_project_filter()
            )
        self.follow_project(chosen or "")

    def follow_project(self, project_path: str) -> None:
        """The episode's Reaper project, chosen here or in Edit and Mix (Ongoing, Mapping): shown, read, and told when
        it changes (the episode saves it, the other tabs open it)."""
        if project_path and project_path != self.followed_path:
            self.followed_path = project_path
            self.followed_project_changed.emit()
        self._show_projects()
        self.read_project()

    def _show_message(self) -> None:
        listener = get_osc_listener()
        if listener.port_error or not listener.is_receiving:
            text = self.tr("Nothing comes from Reaper yet: set up its OSC (click)")
        elif not self.followed_path:
            text = self.tr("Choose the Reaper project to follow")
        else:
            text = ""
        self.message_button.setText(text)
        self.message_button.setVisible(bool(text))

    def _on_message_clicked(self) -> None:
        if get_osc_listener().is_receiving and not get_osc_listener().port_error:
            self.project_combo.showPopup()
        else:
            self.reaper_settings_requested.emit()

    def _show_lines(self, line_indexes: list[int]) -> None:
        """The lines in the setting's color in both views; the first one kept in view (unless the user moved)."""
        tab = self._tab
        lines = tab.state.corrected_script.loaded_script.lines
        color = read_playhead_color()
        line_ranges = [
            HighlightRange(index, 0, len(lines[index].text), color) for index in line_indexes if index < len(lines)
        ]
        tab.script_text_view.set_playhead_ranges(line_ranges)
        tab.script_editor.set_playhead_ranges(tab.state.get_line_lookup().move_ranges_to_elements(line_ranges))
        if line_ranges and time.monotonic() - self._last_user_move > _USER_PAUSE_SECONDS:
            first_line = line_ranges[0].line_index
            keep_block_in_view(tab.script_text_view, tab.script_text_view.document().findBlockByNumber(first_line))
            element_index = tab.state.get_line_lookup().line_to_element(first_line)
            element_blocks = tab.script_editor.list_element_blocks()
            if element_index < len(element_blocks):
                keep_block_in_view(tab.script_editor, element_blocks[element_index])

    def _find_first_clip(self, dialog: DialogLine) -> DialogClip | None:
        """The earliest heard clip of the dialog in the read project."""
        clips = [clip for clip in self._dialog_clips if clip.dialog_line_index == dialog.line_index]
        return min(clips, key=lambda clip: clip.position) if clips else None

    def _note_user_move(self, *_arguments: object) -> None:
        self._last_user_move = time.monotonic()

    def _note_typing(self, script_view: QWidget) -> None:
        """Text changed while the view has the focus: the user typed (a script loaded or replaced does not count)."""
        if script_view.hasFocus():
            self._note_user_move()

    def _get_script_lines(self) -> "_ScriptLines":
        if self._script_lines is None:
            script = self._tab.state.corrected_script
            self._script_lines = _ScriptLines(
                list_dialog_lines(script), list_between_line_indexes(script), len(script.loaded_script.lines)
            )
        return self._script_lines

    def _on_script_changed(self) -> None:
        """The script changed: its dialogs are found again, and linked again to the project's clips."""
        self._script_lines = None
        if read_is_playhead_followed():
            self.read_project()


@dataclass(frozen=True)
class _ScriptLines:
    dialog_lines: tuple[DialogLine, ...]
    between_line_indexes: frozenset[int]
    count: int
