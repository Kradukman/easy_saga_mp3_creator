"""Settings ▸ Dictate: how the user dictates the script (Livetyping, and one line by Cmd+D).

- the language spoken (automatic: the script's dialogs; or French, English), whatever the app's language;
- how often a long sentence is written while it is said;
- the names that may come before a dialog's cue ("Joe says hello"): the script's characters, or any word;
- the local AI model's check of each sentence (on by default; it needs the model of Tools ▸ AI analysis…);
- the table of the cues: each line type and its cues in English and in French (Livetyping uses those of the
  language spoken), typed in the cell (double-click or F2, commas between them) or recorded in one language (Record
  an English cue, Record a French cue: the words heard are added), and the cue said after a name ("says", "dit").
  Long cues wrap. Restore the defaults gives a row its cues back in both languages ("type character", "type
  personnage"…).
Everything is saved at each change (`ui/common/dictation_settings.py`) and used at the next start of a dictation.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QHideEvent, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.common.configuration.sections import PhraseRules, get_field_limits
from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.episode.script.editing.dictation_cues import (
    DEFAULT_SPEAKER_CUES,
    DICTATION_LANGUAGES,
    LanguageCues,
    build_default_cues,
    join_cues,
    list_dictated_types,
    split_cue_text,
)
from easy_saga.core.episode.script.line_types import BETWEEN_SPEECHES_TYPE
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.ai_models import is_language_model_downloaded, is_speech_model_downloaded
from easy_saga.ui.common.color_theme import is_dark_palette
from easy_saga.ui.common.dictation_settings import (
    AUTOMATIC_LANGUAGE,
    is_ai_check_enabled,
    read_dictation_cues,
    read_dictation_language,
    read_piece_seconds,
    save_dictation_cues,
    save_dictation_language,
    save_piece_seconds,
    set_ai_check_enabled,
)
from easy_saga.ui.common.fixed_shortcuts import LINE_DICTATION_SHORTCUT, LIVE_TYPING_SHORTCUT
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.line_type_presentation import build_type_icon, get_type_name
from easy_saga.ui.common.phrase_listener import PhraseListener
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn
from easy_saga.ui.common.theme.spacing import apply_form_spacing, apply_page_margins

_SPEAKER_ROW_KEY = "speaker"
_PIECE_SECONDS_STEP = 0.5
_CUE_PUNCTUATION = re.compile(r"[.,;:!?…\"«»“”]")


@dataclass(frozen=True)
class _CueRow:
    """A row of the table: a line type and its cues in each language, or (element_type None) the cues said after a
    name."""

    element_type: ScriptElementType | None
    cues_by_language: Mapping[str, tuple[str, ...]]

    def list_cues(self, language: str) -> tuple[str, ...]:
        """The row's cues in that language."""
        return self.cues_by_language.get(language, ())


class DictationSettingsPage(QWidget):
    """The Dictate tab of the Settings window."""

    speech_settings_requested = Signal()  # the link to Tools ▸ Rush analysis… (the speech model, to record a cue)
    ai_settings_requested = Signal()  # the link to Tools ▸ AI analysis… (the local AI model, to check sentences)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cue_recorder = PhraseListener(self)
        self._cue_recorder.phrase_heard.connect(self._on_cue_heard)
        self._cue_recorder.stopped.connect(self._on_recording_stopped)
        self._recorded_row: _CueRow | None = None
        self._recorded_language = ENGLISH  # the language of the cue being recorded
        self._build_choices()
        self._build_cue_table()
        self._lay_out()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def hideEvent(self, event: QHideEvent) -> None:
        self._cue_recorder.cancel()  # never listening where the user cannot see it
        self._show_recording(False)
        super().hideEvent(event)

    def retranslate(self) -> None:
        self.explanation_label.setText(
            self.tr(
                "Dictate the script in the Script tab's editor: 🎤 Livetyping ({0}) writes whole lines, "
                "started by their cues: “Perso Joe”, or a character's name and “says”: “Joe says hello”. "
                "{1} dictates only the words of the dialog or indication the cursor is in. "
                "Livetyping uses the cues of the language spoken; while it is not known (Automatic, no dialog yet), "
                "those of both languages."
            ).format(_show_shortcut(LIVE_TYPING_SHORTCUT), _show_shortcut(LINE_DICTATION_SHORTCUT))
        )
        self.language_label.setText(self.tr("Language spoken:"))
        for index, language_name in enumerate((self.tr("Automatic (the script's dialogs)"), "Français", "English")):
            self.language_combo.setItemText(index, language_name)
        self.piece_label.setText(self.tr("Write a long sentence every:"))
        self.piece_spin_box.setSuffix(self.tr(" s"))
        self.piece_spin_box.setToolTip(
            self.tr("Said without a pause, a sentence is written in pieces this long, then corrected at the pause.")
        )
        self.speaker_names_label.setText(self.tr("Names before a dialog's cue:"))
        self.speaker_names_combo.setItemText(0, self.tr("The script's characters"))
        self.speaker_names_combo.setItemText(1, self.tr("Any word"))
        self.speaker_names_combo.setToolTip(
            self.tr("Any word: a new character works at once, but “she says” in a dialog also starts a new line.")
        )
        self.ai_check_box.setText(self.tr("Check each sentence with the local AI model"))
        self.cue_table.setAccessibleName(self.tr("Cues"))
        self._show_record_texts()
        self.restore_button.setText(self.tr("Restore the defaults"))
        self._show_model_links()

    def _build_choices(self) -> None:
        self.explanation_label = build_hint_label()
        self.language_label = QLabel()
        self.language_combo = QComboBox()
        for language in (AUTOMATIC_LANGUAGE, FRENCH, ENGLISH):
            self.language_combo.addItem("", language)
        self.language_combo.setCurrentIndex(max(self.language_combo.findData(read_dictation_language()), 0))
        self.language_combo.activated.connect(lambda _index: save_dictation_language(self.language_combo.currentData()))
        self.piece_label = QLabel()
        self.piece_spin_box = QDoubleSpinBox()
        self.piece_spin_box.setRange(*get_field_limits(PhraseRules, "piece_seconds"))
        self.piece_spin_box.setSingleStep(_PIECE_SECONDS_STEP)
        self.piece_spin_box.setDecimals(1)
        self.piece_spin_box.setValue(read_piece_seconds())
        self.piece_spin_box.valueChanged.connect(save_piece_seconds)
        self.speaker_names_label = QLabel()
        self.speaker_names_combo = QComboBox()
        self.speaker_names_combo.addItems(["", ""])
        self.speaker_names_combo.setCurrentIndex(1 if read_dictation_cues().is_any_name_speaker else 0)
        self.speaker_names_combo.activated.connect(self._on_speaker_names_chosen)
        self.ai_check_box = QCheckBox()
        self.ai_check_box.setChecked(is_ai_check_enabled())
        self.ai_check_box.toggled.connect(set_ai_check_enabled)
        self.ai_check_box.toggled.connect(lambda _is_checked: self._show_model_links())
        self.model_links_label = build_hint_label()
        self.model_links_label.setTextFormat(Qt.TextFormat.RichText)
        self.model_links_label.linkActivated.connect(self._on_model_link_activated)

    def _build_cue_table(self) -> None:
        self.cue_table = DataTable(
            [
                TableColumn(lambda: self.tr("Line type"), self._name_row, icon=self._build_row_icon),
                self._build_cue_column(ENGLISH, lambda: self.tr("Cues in English")),
                self._build_cue_column(FRENCH, lambda: self.tr("Cues in French")),
            ],
            _get_row_key,
            is_sortable=False,
            is_always_wrapped=True,
        )
        self.cue_table.add_row_actions = self._add_row_actions
        self.cue_table.row_chosen.connect(lambda _row: self._show_buttons())
        self.record_buttons = {language: QPushButton() for language in DICTATION_LANGUAGES}
        for language, record_button in self.record_buttons.items():
            record_button.clicked.connect(lambda _checked, language=language: self._on_record_clicked(language))
        self.restore_button = QPushButton()
        self.restore_button.clicked.connect(self._on_restore_clicked)
        self.recording_label = build_hint_label()
        self._show_cues()

    def _build_cue_column(self, language: str, title: Callable[[], str]) -> TableColumn:
        """The column of a language's cues, typed in place."""
        return TableColumn(
            title,
            lambda row: join_cues(row.list_cues(language)),
            tooltip=lambda row: self._describe_cues(row, language),
            edit_text=lambda row, cue_text: self._save_row_cues(row, language, split_cue_text(cue_text)),
            is_wrappable=True,
        )

    def _lay_out(self) -> None:
        choices_layout = QFormLayout()
        apply_form_spacing(choices_layout)
        choices_layout.addRow(self.language_label, self.language_combo)
        choices_layout.addRow(self.piece_label, self.piece_spin_box)
        choices_layout.addRow(self.speaker_names_label, self.speaker_names_combo)
        choices_layout.addRow(self.ai_check_box)
        link_form_labels(choices_layout)
        button_row = QHBoxLayout()
        for record_button in self.record_buttons.values():
            button_row.addWidget(record_button)
        button_row.addWidget(self.restore_button)
        button_row.addStretch()
        page_layout = QVBoxLayout(self)
        apply_page_margins(page_layout)
        page_layout.addWidget(self.explanation_label)
        page_layout.addLayout(choices_layout)
        page_layout.addWidget(self.model_links_label)
        page_layout.addWidget(self.cue_table, stretch=1)
        page_layout.addLayout(button_row)
        page_layout.addWidget(self.recording_label)

    def _show_cues(self) -> None:
        dictation_cues = read_dictation_cues()
        rows = [
            _CueRow(
                element_type,
                {
                    language: _list_row_cues(dictation_cues.get_language_cues(language), element_type)
                    for language in DICTATION_LANGUAGES
                },
            )
            for element_type in (*list_dictated_types(), None)
        ]
        self.cue_table.set_rows(rows)
        self._show_buttons()

    def _show_buttons(self) -> None:
        is_row_chosen = self.cue_table.chosen_row is not None
        for language, record_button in self.record_buttons.items():
            can_record = is_row_chosen if self._recorded_row is None else self._recorded_language == language
            record_button.setEnabled(can_record and is_speech_model_downloaded())
        self.restore_button.setEnabled(is_row_chosen)

    def _show_model_links(self) -> None:
        missing_links = []
        if not is_speech_model_downloaded():
            missing_links.append(
                self.tr('Dictation needs the speech model: <a href="speech">Tools ▸ Rush analysis…</a>')
            )
        if self.ai_check_box.isChecked() and not is_language_model_downloaded():
            missing_links.append(self.tr('The check needs the AI model: <a href="ai">Tools ▸ AI analysis…</a>'))
        self.model_links_label.setText("<br>".join(missing_links))
        self.model_links_label.setVisible(bool(missing_links))
        self._show_buttons()

    def _name_row(self, row: _CueRow) -> str:
        if row.element_type is None:
            return self.tr("Dialog after a character's name")
        return get_type_name(row.element_type)

    def _build_row_icon(self, row: _CueRow) -> QIcon:
        return build_type_icon(row.element_type or BETWEEN_SPEECHES_TYPE, is_dark_palette(self.palette()))

    def _describe_cues(self, row: _CueRow, language: str) -> str:
        cues = row.list_cues(language)
        if not cues:
            return self.tr("No cue: this line type is not started by voice in this language.")
        if row.element_type is None:
            return self.tr("Said after a character's name: “{0} hello” starts that character's dialog.").format(cues[0])
        return self.tr("“{0} …” starts a line of this type. Commas between several cues.").format(cues[0])

    def _add_row_actions(self, menu: QMenu, row: _CueRow) -> None:
        self.cue_table.choose_row_by_key(_get_row_key(row))
        for language, record_button in self.record_buttons.items():
            record_action = menu.addAction(
                record_button.text(), lambda language=language: self._on_record_clicked(language)
            )
            record_action.setEnabled(record_button.isEnabled())
        menu.addAction(self.restore_button.text(), self._on_restore_clicked)

    def _on_restore_clicked(self) -> None:
        row = self.cue_table.chosen_row
        if row is not None:
            for language in DICTATION_LANGUAGES:
                self._save_row_cues(row, language, _build_default_row_cues(row.element_type, language))

    def _save_row_cues(self, row: _CueRow, language: str, cues: tuple[str, ...]) -> None:
        """Save a row's cues in one language (the other language's stay)."""
        dictation_cues = read_dictation_cues()
        language_cues = dictation_cues.get_language_cues(language)
        if row.element_type is None:
            language_cues = replace(language_cues, speaker_cues=cues)
        else:
            language_cues = replace(language_cues, cues_by_type={**language_cues.cues_by_type, row.element_type: cues})
        save_dictation_cues(
            replace(dictation_cues, cues_by_language={**dictation_cues.cues_by_language, language: language_cues})
        )
        shown_row = self._find_row(row.element_type)
        self.cue_table.replace_row(_CueRow(row.element_type, {**shown_row.cues_by_language, language: cues}))

    def _find_row(self, element_type: ScriptElementType | None) -> _CueRow:
        return next(row for row in self.cue_table.rows if row.element_type == element_type)

    def _on_speaker_names_chosen(self, index: int) -> None:
        save_dictation_cues(replace(read_dictation_cues(), is_any_name_speaker=index == 1))

    def _on_record_clicked(self, language: str) -> None:
        if self._recorded_row is not None:
            self._cue_recorder.stop()  # what was said is still heard
            if not self._cue_recorder.is_busy():
                self._show_recording(False)
                self.recording_label.setText(self.tr("Nothing heard."))
            return
        row = self.cue_table.chosen_row
        if row is None:
            return
        refusal = self._cue_recorder.start(language, "", None)  # heard in the cue's language
        if refusal is not None:
            self.recording_label.setText(refusal)
            return
        self._recorded_row, self._recorded_language = row, language
        self._show_recording(True)

    def _on_cue_heard(self, _phrase_number: int, heard_text: str) -> None:
        recorded_row, recorded_language = self._recorded_row, self._recorded_language
        self._cue_recorder.stop()
        self._show_recording(False)
        heard_cue = _CUE_PUNCTUATION.sub("", heard_text).strip().lower()
        if recorded_row is None or not heard_cue:
            self.recording_label.setText(self.tr("Nothing heard."))
            return
        current_cues = self._find_row(recorded_row.element_type).list_cues(recorded_language)
        self._save_row_cues(recorded_row, recorded_language, tuple(dict.fromkeys((*current_cues, heard_cue))))
        self.recording_label.setText(self.tr("Heard: “{0}”, added to the cues.").format(heard_cue))

    def _on_recording_stopped(self, reason: str) -> None:
        self._show_recording(False)
        self.recording_label.setText(reason)

    def _show_recording(self, is_recording: bool) -> None:
        if not is_recording:
            self._recorded_row = None
        self._show_record_texts()
        self.recording_label.setText(self.tr("Say the cue, then pause…") if is_recording else "")
        self._show_buttons()

    def _show_record_texts(self) -> None:
        record_texts = {ENGLISH: self.tr("Record an English cue"), FRENCH: self.tr("Record a French cue")}
        for language, record_button in self.record_buttons.items():
            is_recording_language = self._recorded_row is not None and self._recorded_language == language
            record_button.setText(self.tr("Stop") if is_recording_language else record_texts[language])

    def _on_model_link_activated(self, link: str) -> None:
        if link == "ai":
            self.ai_settings_requested.emit()
        else:
            self.speech_settings_requested.emit()


def _list_row_cues(language_cues: LanguageCues, element_type: ScriptElementType | None) -> tuple[str, ...]:
    return language_cues.speaker_cues if element_type is None else language_cues.list_cues(element_type)


def _build_default_row_cues(element_type: ScriptElementType | None, language: str) -> tuple[str, ...]:
    return build_default_cues(element_type, language) if element_type else DEFAULT_SPEAKER_CUES[language]


def _get_row_key(row: _CueRow) -> str:
    return row.element_type.value if row.element_type else _SPEAKER_ROW_KEY


def _show_shortcut(shortcut: str) -> str:
    """The keys as the system writes them (Cmd+D on macOS, Ctrl+D elsewhere)."""
    return QKeySequence(shortcut).toString(QKeySequence.SequenceFormat.NativeText)
