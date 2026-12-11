"""The AI second opinion on the directions of a script: run in the background, cancel, show its progress.

`AiRefinementController` runs the AI on the rules' analysis of the episode state and gives the state the result
(`script_refined` then asks the tab to show it). Edited text is typed by the user: no AI.
The status label says what the AI does ("AI: 3/12 directions…").
"""

import threading
from functools import partial

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel

from easy_saga.core.episode.script.analysis.ai_type_refinement import build_user_type_examples, count_ai_typed_segments
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.episode_state import EpisodeScriptState
from easy_saga.ui.common.ai_models import (
    are_ai_models_downloaded,
    get_shared_ai_models,
    is_ai_analysis_enabled,
    run_ai_type_refinement,
)
from easy_saga.ui.common.background_task import BackgroundTask, ProgressSignals


class AiRefinementController(QObject):
    """One AI run at a time; a newer run or `cancel` makes the running one's result ignored."""

    script_refined = Signal()  # the state has the AI's types: show them, save the episode

    def __init__(self, status_label: QLabel, state: EpisodeScriptState) -> None:
        super().__init__(status_label)
        self._status_label = status_label
        self._state = state
        self._cancel_event: threading.Event | None = None
        self._progress_signals = ProgressSignals()
        self._progress_signals.progress_changed.connect(self._on_progress)

    def start(self) -> None:
        """Retype the uncertain directions in the background (the user's corrections are its examples)."""
        if self._state.is_text_edited or not is_ai_analysis_enabled():
            self.cancel()
            return
        if not are_ai_models_downloaded():
            self._status_label.setText(self.tr('<a href="ai">AI analysis available: download the models…</a>'))
            return
        if self._cancel_event is not None:
            self._cancel_event.set()  # a newer analysis replaces the running one
        self._cancel_event = threading.Event()
        ai_task = BackgroundTask(
            run_ai_type_refinement,
            self._state.rule_based_script,
            get_shared_ai_models(),
            build_user_type_examples(self._state.type_corrections),
            self._progress_signals.progress_changed.emit,
            self._cancel_event.is_set,
        )
        ai_task.signals.succeeded.connect(partial(self._on_finished, self._cancel_event, self._state.rule_based_script))
        ai_task.signals.failed.connect(partial(self._on_failed, self._cancel_event))
        self._status_label.setText(self.tr("AI: loading…"))
        ai_task.start()

    def cancel(self) -> None:
        """Stop the running AI (its result is ignored) and clear the status."""
        if self._cancel_event is not None:
            self._cancel_event.set()
            self._cancel_event = None
        self._status_label.setText("")

    def stop(self) -> bool:
        """The user turned the AI off: stop it, the state goes back to the rules' types (True if it changed)."""
        self.cancel()
        if self._state.automatic_script is self._state.rule_based_script:
            return False
        self._state.set_automatic_script(self._state.rule_based_script)
        return True

    def is_running(self) -> bool:
        """True while the AI refinement runs."""
        return self._cancel_event is not None

    def _on_progress(self, reviewed_count: int, total_count: int) -> None:
        self._status_label.setText(self.tr("AI: {0}/{1} directions…").format(reviewed_count, total_count))

    def _on_finished(
        self, cancel_event: threading.Event, source_script: AnalyzedScript, refined_script: AnalyzedScript
    ) -> None:
        if cancel_event is not self._cancel_event or source_script is not self._state.rule_based_script:
            return  # cancelled, replaced by a newer run, or another script was opened meanwhile
        self._cancel_event = None
        self._state.set_automatic_script(refined_script)
        self._status_label.setText(
            self.tr("AI: {0} directions retyped").format(count_ai_typed_segments(refined_script))
        )
        self._status_label.setToolTip(
            self.tr("Dashed underline: type chosen by the AI. Right-click the text to change it.")
        )
        self.script_refined.emit()

    def _on_failed(self, cancel_event: threading.Event, error_message: str) -> None:
        if cancel_event is not self._cancel_event:
            return
        self._cancel_event = None
        self._status_label.setText(self.tr("AI analysis failed"))
        self._status_label.setToolTip(error_message)
