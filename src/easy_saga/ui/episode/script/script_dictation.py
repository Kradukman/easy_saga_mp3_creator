"""Dictation into the Script tab's editor: whole lines with their cues (Livetyping), or one line's words (Cmd+D).

One microphone for both (`ui/common/phrase_listener.py`); they never run together. What is said is written while it is
said (each piece rewrites the sentence), then the whole sentence is heard again at the pause and corrected:
1. the names and words it misheard (`core/.../editing/dictation_correction.py`: the script's characters, the glossary,
   the script's own words), at once;
2. then, when the user wants it (Settings ▸ Dictate) and the local AI model is downloaded, the model's check, in the
   background, keeping only the changes from a doubtful word to a known one.
Each sentence is one undo step (`editor/editor_dictation.py`). The settings are read at each start: Livetyping's
cues, the language, the pieces' length, the AI check.
A line dictated alone gets its sentences one after the other; dictating stops when the cursor leaves the line (Return
to type the next character), and what was said is still written in it.
"""

from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QTextCursor

from easy_saga.core.application.sound_library.sound_glossary import load_built_in_glossary
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.spelling_dictionaries import FRENCH
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.script.dialog_spelling import detect_dialog_language
from easy_saga.core.episode.script.editing.dictation_commands import (
    DictatedLine,
    build_dictation_prompt,
    build_names_prompt,
    parse_dictation,
)
from easy_saga.core.episode.script.editing.dictation_correction import (
    DictationVocabulary,
    WordCorrection,
    build_check_system_message,
    fix_doubtful_words,
    keep_safe_changes,
    prepare_vocabulary,
)
from easy_saga.core.episode.script.editing.dictation_cues import DictationCues, LanguageCues
from easy_saga.core.episode.script.line_types import is_cue_type, is_dialog_type, is_dictated_alone_type
from easy_saga.ui.common.ai_models import get_shared_ai_models, is_language_model_downloaded
from easy_saga.ui.common.background_task import BackgroundTask
from easy_saga.ui.common.dictation_settings import (
    AUTOMATIC_LANGUAGE,
    is_ai_check_enabled,
    read_dictation_cues,
    read_dictation_language,
    read_piece_seconds,
)
from easy_saga.ui.common.phrase_listener import PhraseListener
from easy_saga.ui.common.sound_analysis_settings import get_user_glossary
from easy_saga.ui.episode.script.editor.editor_dictation import DictatedSentence
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor


@dataclass
class _DictationStart:
    """What a start of the dictation applies to the phrases said from `first_phrase_number` on."""

    first_phrase_number: int
    is_livetyping: bool
    dictation_cues: DictationCues
    language: str | None  # the language spoken (None: not known yet, the model hears it): its cues are used
    vocabulary: DictationVocabulary
    is_ai_checked: bool
    next_position: QTextCursor | None = None  # a line dictated alone: where its next sentence goes


class ScriptDictation(QObject):
    """Livetyping and the dictation of one line, into `script_editor`."""

    state_changed = Signal()  # on, off, or the dictated line changed
    status_changed = Signal(str)  # rich text for the user (the speech model's link, what was corrected…)

    def __init__(self, script_editor: ScriptEditor) -> None:
        super().__init__(script_editor)
        self._script_editor = script_editor
        self._listener = PhraseListener(self)
        self._listener.piece_heard.connect(self._on_piece_heard)
        self._listener.phrase_heard.connect(self._on_phrase_heard)
        self._listener.busy_changed.connect(lambda _is_busy: self._show_state())
        self._listener.stopped.connect(self._on_stopped_by_itself)
        self._starts: list[_DictationStart] = []
        self._sentences: dict[int, DictatedSentence] = {}
        self._line_cursor: QTextCursor | None = None  # the line dictated alone, followed through the edits
        script_editor.cursorPositionChanged.connect(self._on_cursor_moved)

    def start_livetyping(self) -> bool:
        """Listen for whole lines with their cues; False (said in the status) when it cannot."""
        self._line_cursor = None
        return self._start(is_livetyping=True)

    def start_line(self) -> bool:
        """Listen for the words of the cursor's line (a dialog or an indication); False when it cannot."""
        if not self.can_dictate_line():
            self.status_changed.emit(self.tr("Dictate a line: put the cursor in a dialog or an indication."))
            return False
        self._line_cursor = QTextCursor(self._script_editor.textCursor())
        return self._start(is_livetyping=False)

    def toggle_line(self) -> None:
        """Cmd+D: dictate the cursor's line, or stop."""
        if self.is_on():
            self.stop()
        else:
            self.start_line()

    def stop(self) -> None:
        """Stop listening; what was said is still written."""
        self._listener.stop()
        self._line_cursor = None
        self._show_state()

    def cancel(self) -> None:
        """Stop listening and drop what was not written yet (the editor is hidden, or read only)."""
        self._listener.cancel()
        self._line_cursor = None
        self._sentences.clear()
        self._show_state()

    def is_on(self) -> bool:
        """True while the microphone listens."""
        return self._listener.is_on()

    def is_livetyping(self) -> bool:
        """True while Livetyping listens."""
        return self.is_on() and bool(self._starts) and self._starts[-1].is_livetyping

    def get_dictated_block_number(self) -> int | None:
        """The line dictated alone (its block number), None when none is."""
        if not self.is_on() or self._line_cursor is None:
            return None
        return self._line_cursor.blockNumber()

    def can_dictate_line(self) -> bool:
        """True when the cursor's line can be dictated alone (a dialog, an indication, while editing)."""
        return not self._script_editor.isReadOnly() and is_dictated_alone_type(self._script_editor.get_current_type())

    def _start(self, is_livetyping: bool) -> bool:
        if self.is_on():
            self._listener.stop()  # the other dictation: what it heard is still written
        dictation_start = self._build_start(is_livetyping)
        names = dictation_start.vocabulary.character_names
        prompt = (
            build_dictation_prompt(dictation_start.dictation_cues, names, dictation_start.language)
            if is_livetyping
            else build_names_prompt(names)
        )
        refusal = self._listener.start(dictation_start.language, prompt, read_piece_seconds())
        if refusal is not None:
            self._line_cursor = None
            self.status_changed.emit(refusal)
            self._show_state()
            return False
        self._starts.append(dictation_start)
        BackgroundTask(prepare_vocabulary, dictation_start.vocabulary).start()  # the dictionary, ready at the pause
        self._show_state()
        return True

    def _build_start(self, is_livetyping: bool) -> _DictationStart:
        dictation_cues = read_dictation_cues()
        language = self._read_language()
        next_position = None
        if not is_livetyping:
            next_position = QTextCursor(self._script_editor.textCursor())
            next_position.clearSelection()
            next_position.setKeepPositionOnInsert(True)  # Return typed there: the sentence stays in its line
        return _DictationStart(
            self._listener.get_next_phrase_number(),
            is_livetyping,
            dictation_cues,
            language,
            self._build_vocabulary(dictation_cues.get_language_cues(language), language),
            is_ai_check_enabled(),
            next_position,
        )

    def _build_vocabulary(self, language_cues: LanguageCues, language: str | None) -> DictationVocabulary:
        """The script's characters and words, the glossary's words and the cues' words: what a word may become."""
        script_elements = self._script_editor.get_elements()
        character_names = tuple(
            dict.fromkeys(element.text.strip() for element in script_elements if is_cue_type(element.element_type))
        )
        shortest_letters = get_configuration().dictation.correction.shortest_script_word_letters
        script_words = {
            word for element in script_elements for word in element.text.split() if len(word) >= shortest_letters
        }
        cue_words = {word for cues in language_cues.cues_by_type.values() for cue in cues for word in split_words(cue)}
        glossary_words = set(load_built_in_glossary()) | set(get_user_glossary())
        known_words = tuple(
            sorted(glossary_words | cue_words | {word.strip(".,;:!?…\"'()[]") for word in script_words})
        )
        return DictationVocabulary(language or FRENCH, tuple(name for name in character_names if name), known_words)

    def _read_language(self) -> str | None:
        """The language chosen in Settings ▸ Dictate, else the script's dialogs' (None: no dialog yet, the model hears
        it)."""
        chosen_language = read_dictation_language()
        if chosen_language != AUTOMATIC_LANGUAGE:
            return chosen_language
        dialog_texts = [
            element.text for element in self._script_editor.get_elements() if is_dialog_type(element.element_type)
        ]
        return detect_dialog_language(dialog_texts) if any(text.strip() for text in dialog_texts) else None

    def _find_start(self, phrase_number: int) -> _DictationStart | None:
        """The start a phrase was said after."""
        return next((start for start in reversed(self._starts) if start.first_phrase_number <= phrase_number), None)

    def _on_piece_heard(self, phrase_number: int, heard_text: str) -> None:
        dictation_start = self._find_start(phrase_number)
        if dictation_start is not None:
            self._write(phrase_number, dictation_start, heard_text)

    def _on_phrase_heard(self, phrase_number: int, heard_text: str) -> None:
        dictation_start = self._find_start(phrase_number)
        if dictation_start is None:
            return
        fixed_text, corrections = fix_doubtful_words(
            heard_text, dictation_start.vocabulary, get_configuration().dictation.correction
        )
        self._write(phrase_number, dictation_start, fixed_text)
        self._show_corrections(corrections)
        if dictation_start.is_ai_checked and is_language_model_downloaded() and fixed_text.strip():
            self._check_with_ai(phrase_number, dictation_start, fixed_text)
        else:
            self._sentences.pop(phrase_number, None)

    def _check_with_ai(self, phrase_number: int, dictation_start: _DictationStart, fixed_text: str) -> None:
        """The local AI model's corrected sentence, in the background; its safe changes are written then."""
        check_task = BackgroundTask(
            get_shared_ai_models().label_reranker.model.answer,
            build_check_system_message(dictation_start.vocabulary, get_configuration().dictation.correction),
            fixed_text,
            get_configuration().dictation.correction.checked_sentence_largest_tokens,
        )
        check_task.signals.succeeded.connect(partial(self._on_checked, phrase_number, dictation_start, fixed_text))
        check_task.signals.failed.connect(lambda _error: self._sentences.pop(phrase_number, None))
        check_task.start()

    def _on_checked(
        self, phrase_number: int, dictation_start: _DictationStart, fixed_text: str, proposed_text: str
    ) -> None:
        checked_text, corrections = keep_safe_changes(
            fixed_text,
            proposed_text,
            dictation_start.vocabulary,
            get_configuration().dictation.correction,
        )
        if corrections and phrase_number in self._sentences:
            self._write(phrase_number, dictation_start, checked_text)
            self._show_corrections(corrections)
        self._sentences.pop(phrase_number, None)

    def _write(self, phrase_number: int, dictation_start: _DictationStart, sentence_text: str) -> None:
        """Write this version of the sentence (a line dictated alone: after the sentences before it)."""
        if self._script_editor.isReadOnly() or not sentence_text.strip():
            return
        dictated_sentence = self._sentences.get(phrase_number)
        if dictated_sentence is None:
            position = dictation_start.next_position.position() if dictation_start.next_position else None
            dictated_sentence = self._script_editor.start_dictated_sentence(position)
            self._sentences[phrase_number] = dictated_sentence
        self._script_editor.write_dictated_sentence(
            dictated_sentence, self._build_lines(dictation_start, sentence_text)
        )
        if dictation_start.next_position is not None:
            dictation_start.next_position.setPosition(dictated_sentence.get_end_position())

    def _build_lines(self, dictation_start: _DictationStart, sentence_text: str) -> list[DictatedLine]:
        if not dictation_start.is_livetyping:
            return [DictatedLine(None, sentence_text.strip())]  # the line's words, whatever they say
        return parse_dictation(
            sentence_text,
            dictation_start.dictation_cues,
            dictation_start.vocabulary.character_names,
            dictation_start.language,
        )

    def _on_cursor_moved(self) -> None:
        """A line dictated alone: the cursor left it (Return, a click elsewhere), dictating stops."""
        if self._line_cursor is None or not self.is_on():
            return
        if self._script_editor.textCursor().blockNumber() != self._line_cursor.blockNumber():
            self.stop()

    def _on_stopped_by_itself(self, reason: str) -> None:
        self._line_cursor = None
        self.status_changed.emit(reason)
        self.state_changed.emit()

    def _show_state(self) -> None:
        if self.is_on() and self._line_cursor is not None:
            self.status_changed.emit(
                self.tr("Writing…") if self._listener.is_busy() else self.tr("Dictating the line…")
            )
        elif self.is_on():
            self.status_changed.emit(self.tr("Writing…") if self._listener.is_busy() else self.tr("Listening…"))
        elif self._listener.is_busy():
            self.status_changed.emit(self.tr("Writing…"))
        self.state_changed.emit()

    def _show_corrections(self, corrections: list[WordCorrection]) -> None:
        if corrections:
            corrected_words = ", ".join(
                self.tr("“{0}” → “{1}”").format(correction.heard_text, correction.written_text)
                for correction in corrections
            )
            self.status_changed.emit(self.tr("Corrected: {0}").format(corrected_words))
