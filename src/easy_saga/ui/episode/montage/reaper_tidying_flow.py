"""Tidying a Reaper project from Montage ▸ Ongoing, step by step, with the user's answers.

1. The project is copied into the Easy Saga project's backups (`reaper_backups/<episode>/<name> <date>.rpp`) before
   anything else: if that fails, nothing is written.
2. It is read and tidied (`reaper_project_tidying.py`).
3. The tracks to remove that carry effects, sends or automation are listed: the user checks those to remove.
4. The result is written over the original, or as "<name> tidied.rpp" beside it (the user's choice).
"""

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QMessageBox, QVBoxLayout, QWidget

from easy_saga.core.common.file_writing import write_text_atomically
from easy_saga.core.episode.montage.reaper_project_reading import read_reaper_project, write_reaper_project_text
from easy_saga.core.episode.montage.reaper_project_tidying import (
    AskedTrack,
    TidyingChoices,
    TidyingSummary,
    apply_tidying,
    build_backup_path,
    choose_tidied_project_path,
    plan_tidying,
)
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
    written_path: Path
    backup_path: Path
    summary: TidyingSummary


def tidy_reaper_project(parent: QWidget, request: TidyingRequest) -> TidyingOutcome | None:
    """Back up, tidy and write the project; None when it failed (the user was told) or the user cancelled."""
    reaper_project_path = request.reaper_project_path
    backup_path = build_backup_path(request.project_folder, request.episode_id, reaper_project_path, datetime.now())
    try:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(reaper_project_path, backup_path)
        project = read_reaper_project(reaper_project_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        _warn(
            parent,
            QCoreApplication.translate("ReaperTidyingFlow", "{0} could not be read or backed up:\n{1}").format(
                reaper_project_path.name, error
            ),
        )
        return None
    plan = plan_tidying(project, request.choices)
    kept_indexes = ask_kept_tracks(parent, plan.asked_tracks) if plan.asked_tracks else frozenset()
    if kept_indexes is None:
        return None
    tidied_project, summary = apply_tidying(plan, kept_indexes)
    written_path = (
        choose_tidied_project_path(reaper_project_path) if request.is_new_project_created else reaper_project_path
    )
    try:
        write_text_atomically(written_path, write_reaper_project_text(tidied_project))
    except OSError as error:
        _warn(
            parent,
            QCoreApplication.translate("ReaperTidyingFlow", "{0} could not be written:\n{1}").format(
                written_path.name, error
            ),
        )
        return None
    return TidyingOutcome(written_path, backup_path, summary)


def ask_kept_tracks(parent: QWidget, asked_tracks: tuple[AskedTrack, ...]) -> frozenset[int] | None:
    """The tracks the user keeps among those carrying effects, sends or automation; None: cancelled."""
    asked_dialog = AskedTracksDialog(parent, asked_tracks)
    if not asked_dialog.exec():
        return None
    return asked_dialog.get_kept_indexes()


class AskedTracksDialog(QDialog):
    """One check box per track or folder left empty that carries effects, sends or automation: checked, removed."""

    def __init__(self, parent: QWidget, asked_tracks: tuple[AskedTrack, ...]) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Tracks with effects"))
        self._asked_tracks = asked_tracks
        explanation_label = build_hint_label()
        explanation_label.setText(
            self.tr(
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
        return frozenset(
            asked.index
            for asked, check_box in zip(self._asked_tracks, self.remove_check_boxes, strict=True)
            if not check_box.isChecked()
        )


def _warn(parent: QWidget, message: str) -> None:
    QMessageBox.warning(
        parent, QCoreApplication.translate("ReaperTidyingFlow", "Cannot tidy the Reaper project"), message
    )
