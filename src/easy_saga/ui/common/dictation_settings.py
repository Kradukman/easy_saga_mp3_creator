"""The dictation's settings of this computer (Settings ▸ Dictate), read by the Script tab's dictation at each start.

- the cues of each line type and the speaker cues, in English and in French (`core/.../editing/dictation_cues.py`,
  saved as JSON);
- the language spoken: automatic (the script's dialogs), French or English, whatever the app's language;
- how often a long sentence is written while it is said (seconds; dictation.toml [phrases] until the user sets it);
- whether each sentence is checked by the local AI model (on by default; it runs only when the model is downloaded).
"""

from dataclasses import fields

from PySide6.QtCore import QSettings

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import PhraseRules
from easy_saga.core.common.spelling_dictionaries import ENGLISH, FRENCH
from easy_saga.core.episode.script.editing.dictation_cues import (
    DictationCues,
    dictation_cues_from_json,
    dictation_cues_to_json,
)

LIVE_TYPING_SHORTCUT = "Ctrl+Shift+D"  # Cmd+Shift+D on macOS: Livetyping on / off
LINE_DICTATION_SHORTCUT = "Ctrl+D"  # Cmd+D on macOS: dictate the cursor's line, or stop
DICTATION_CUES_SETTING = "dictation/cues"
DICTATION_LANGUAGE_SETTING = "dictation/language"
PIECE_SECONDS_SETTING = "dictation/piece_seconds"
AI_CHECK_SETTING = "dictation/ai_check"
AUTOMATIC_LANGUAGE = "auto"
DICTATION_LANGUAGES = (AUTOMATIC_LANGUAGE, FRENCH, ENGLISH)


def read_dictation_cues() -> DictationCues:
    """The user's cues (the defaults until they change some)."""
    return dictation_cues_from_json(str(QSettings().value(DICTATION_CUES_SETTING, "")))


def save_dictation_cues(dictation_cues: DictationCues) -> None:
    """Save the cues."""
    QSettings().setValue(DICTATION_CUES_SETTING, dictation_cues_to_json(dictation_cues))


def read_dictation_language() -> str:
    """AUTOMATIC_LANGUAGE, FRENCH or ENGLISH."""
    saved_language = QSettings().value(DICTATION_LANGUAGE_SETTING, AUTOMATIC_LANGUAGE)
    return saved_language if saved_language in DICTATION_LANGUAGES else AUTOMATIC_LANGUAGE


def save_dictation_language(language: str) -> None:
    """Save the language spoken."""
    QSettings().setValue(DICTATION_LANGUAGE_SETTING, language)


def read_piece_seconds() -> float:
    """How often a sentence said without a pause is written (seconds; the configuration's until the user sets it)."""
    default = get_configuration().dictation.phrases.piece_seconds
    smallest, largest = get_piece_seconds_limits()
    return min(max(QSettings().value(PIECE_SECONDS_SETTING, default, type=float), smallest), largest)


def get_piece_seconds_limits() -> tuple[float, float]:
    """The shortest and longest piece the user may choose (the configuration's limits)."""
    piece_field = next(rule_field for rule_field in fields(PhraseRules) if rule_field.name == "piece_seconds")
    return piece_field.metadata["smallest"], piece_field.metadata["largest"]


def save_piece_seconds(piece_seconds: float) -> None:
    """Save how often a long sentence is written."""
    QSettings().setValue(PIECE_SECONDS_SETTING, piece_seconds)


def is_ai_check_enabled() -> bool:
    """Whether each dictated sentence is checked by the local AI model."""
    return QSettings().value(AI_CHECK_SETTING, True, type=bool)


def set_ai_check_enabled(is_enabled: bool) -> None:
    """Save whether the sentences are checked by the local AI model."""
    QSettings().setValue(AI_CHECK_SETTING, is_enabled)
