"""Changing a Reaper project from Edit and Mix ▸ Ongoing, step by step, with the user's answers (Tidy, Move the places'
automation, Add places: `change_reaper_project`).

1. The project is copied into the Easy Saga project's backups (`reaper_backups/<episode>/<name> <date>.rpp`) before
   anything else: if that fails, nothing is written.
2. It is read and changed: tidied (`reaper_project_tidying.py`; the tracks to remove that carry effects, sends or
   automation are listed: the user checks those to remove), or its places' automation moved (`place_automation.py`).
3. The result is written over the original, or beside it as a new project ("<name> tidied.rpp", "<name> places.rpp"),
   the user's choice.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QMessageBox, QVBoxLayout, QWidget

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.montage.reaper_backups import back_up_reaper_project
from easy_saga.core.episode.montage.reaper_project_tidying import (
    AskedTrack,
    TidyingChoices,
    TidyingSummary,
    apply_tidying,
    choose_tidied_project_path,
    plan_tidying,
)
from easy_saga.core.reaper.reaper_project_reading import ReaperProject, read_reaper_project, write_reaper_project_text
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme.spacing import apply_dialog_margins


@dataclass(frozen=True)
class TidyingRequest:
    """What to tidy and where: the Reaper project, the Easy Saga project's folder (for the backup), the episode."""

    reaper_project_path: Path
    project_folder: Path
    episode_id: str
    choices: TidyingChoices
    is_new_project_created: bool


@dataclass(frozen=True)
class TidyingOutcome:
    """What a tidying wrote: the project, its backup, and the summary told to the user."""

    written_path: Path
    backup_path: Path
    summary: TidyingSummary


@dataclass(frozen=True)
class ProjectChange:
    """A change to write in a Reaper project: the project, the Easy Saga project's folder (for the backup), the
    episode, over the original or as a new project (named by `choose_new_path`), and what a failure is called."""

    reaper_project_path: Path
    project_folder: Path
    episode_id: str
    is_new_project_created: bool
    choose_new_path: Callable[[Path], Path]
    failure_title: str


def change_reaper_project(
    parent: QWidget, request: ProjectChange, change: Callable[[ReaperProject], ReaperProject | None]
) -> tuple[Path, Path] | None:
    """Back up, read, change (`change` gives None when the user cancelled) and write the project; (written path,
    backup path), or None when it failed (the user was told) or was cancelled."""
    reaper_project_path = request.reaper_project_path
    try:
        backup_path = back_up_reaper_project(
            request.project_folder, request.episode_id, reaper_project_path, datetime.now()
        )
        project = read_reaper_project(reaper_project_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        message = QCoreApplication.translate("ReaperTidyingFlow", "{0} could not be read or backed up:\n{1}")
        _warn(parent, request.failure_title, message.format(reaper_project_path.name, error))
        return None
    changed_project = change(project)
    if changed_project is None:
        return None
    written_path = (
        request.choose_new_path(reaper_project_path) if request.is_new_project_created else reaper_project_path
    )
    try:
        write_text_atomically(written_path, write_reaper_project_text(changed_project))
    except OSError as error:
        message = QCoreApplication.translate("ReaperTidyingFlow", "{0} could not be written:\n{1}")
        _warn(parent, request.failure_title, message.format(written_path.name, error))
        return None
    return written_path, backup_path


def tidy_reaper_project(parent: QWidget, request: TidyingRequest) -> TidyingOutcome | None:
    """Back up, tidy and write the project; None when it failed (the user was told) or the user cancelled."""
    summaries: list[TidyingSummary] = []

    def tidy(project: ReaperProject) -> ReaperProject | None:
        plan = plan_tidying(project, request.choices)
        kept_indexes = ask_kept_tracks(parent, plan.asked_tracks) if plan.asked_tracks else frozenset()
        if kept_indexes is None:
            return None
        tidied_project, summary = apply_tidying(plan, kept_indexes)
        summaries.append(summary)
        return tidied_project

    change = ProjectChange(
        request.reaper_project_path,
        request.project_folder,
        request.episode_id,
        request.is_new_project_created,
        choose_tidied_project_path,
        QCoreApplication.translate("ReaperTidyingFlow", "Cannot tidy the Reaper project"),
    )
    written = change_reaper_project(parent, change, tidy)
    if written is None:
        return None
    written_path, backup_path = written
    return TidyingOutcome(written_path, backup_path, summaries[0])


def ask_kept_tracks(
    parent: QWidget, asked_tracks: tuple[AskedTrack, ...], explanation: str | None = None
) -> frozenset[int] | None:
    """The tracks the user keeps among those carrying effects, sends or automation (or, with `explanation`, among
    others it explains); None: cancelled."""
    asked_dialog = AskedTracksDialog(parent, asked_tracks, explanation)
    if not asked_dialog.exec():
        return None
    return asked_dialog.get_kept_indexes()


class AskedTracksDialog(QDialog):
    """One check box per track or folder left empty that carries effects, sends or automation (or others, as
    `explanation` says): checked, removed. None is checked at first."""

    def __init__(self, parent: QWidget, asked_tracks: tuple[AskedTrack, ...], explanation: str | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Tracks with effects"))
        self._asked_tracks = asked_tracks
        explanation_label = build_hint_label()
        explanation_label.setText(
            explanation
            or self.tr(
                "These tracks are left without clips, but they have effects, sends or automation. Check those to "
                "remove; the others stay, empty."
            )
        )
        self.remove_check_boxes = [
            QCheckBox(self.tr("{0} (folder)").format(asked.name) if asked.is_folder else asked.name)
            for asked in asked_tracks
        ]
        dialog_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dialog_buttons.accepted.connect(self.accept)
        dialog_buttons.rejected.connect(self.reject)
        style_state.set_primary_buttons(dialog_buttons)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(explanation_label)
        for check_box in self.remove_check_boxes:
            dialog_layout.addWidget(check_box)
        dialog_layout.addWidget(dialog_buttons)

    def get_kept_indexes(self) -> frozenset[int]:
        """The tracks the user keeps (not ticked for removal)."""
        return frozenset(
            asked.index
            for asked, check_box in zip(self._asked_tracks, self.remove_check_boxes, strict=True)
            if not check_box.isChecked()
        )


def _warn(parent: QWidget, title: str, message: str) -> None:
    QMessageBox.warning(parent, title, message)
