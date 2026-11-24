"""The sound analysis settings, kept per computer in QSettings (Tools ▸ Sound analysis…): how both models' answers
are combined into tags, how many tags at most, and the user's own words (CLAP may tag a sound with any of them).

Changing the mode, the weight or the number of tags only recomputes the tags from the saved scores; changing the
words makes the sounds to be analysed again (`get_analysis_model_names`), as CLAP must compare them with each sound.
"""

import hashlib

from PySide6.QtCore import QSettings

from easy_saga.core.application.sound_library.library_scan import SoundAnalysis
from easy_saga.core.application.sound_library.sound_tag_fusion import (
    DEFAULT_MAX_TAGS,
    DEFAULT_TAGGER_WEIGHT,
    FusionMode,
    FusionSettings,
    choose_tags,
)
from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.sound_tagger import SoundTagger

FUSION_MODE_SETTING = "sound_library/fusion_mode"
TAGGER_WEIGHT_SETTING = "sound_library/tagger_weight"
MAX_TAGS_SETTING = "sound_library/max_tags"
OWN_WORDS_SETTING = "sound_library/own_words"  # comma-separated words
_WORDS_SIGNATURE_LENGTH = 8


def get_fusion_settings() -> FusionSettings:
    saved_mode = QSettings().value(FUSION_MODE_SETTING, FusionMode.CASCADE.value)
    fusion_mode = next((mode for mode in FusionMode if mode.value == saved_mode), FusionMode.CASCADE)
    return FusionSettings(
        mode=fusion_mode,
        tagger_weight=QSettings().value(TAGGER_WEIGHT_SETTING, DEFAULT_TAGGER_WEIGHT, type=float),
        max_tags=QSettings().value(MAX_TAGS_SETTING, DEFAULT_MAX_TAGS, type=int),
        own_words=get_own_words(),
    )


def set_fusion_settings(fusion_mode: FusionMode, tagger_weight: float, max_tags: int) -> None:
    QSettings().setValue(FUSION_MODE_SETTING, fusion_mode.value)
    QSettings().setValue(TAGGER_WEIGHT_SETTING, tagger_weight)
    QSettings().setValue(MAX_TAGS_SETTING, max_tags)


def get_own_words() -> tuple[str, ...]:
    """The user's words, each once, in their order (blank ones dropped)."""
    saved_text = QSettings().value(OWN_WORDS_SETTING, "")
    return tuple(dict.fromkeys(word.strip() for word in saved_text.split(",") if word.strip()))


def set_own_words(words_text: str) -> None:
    QSettings().setValue(OWN_WORDS_SETTING, words_text)


def get_analysis_model_names() -> tuple[str, ...]:
    """What an analysis was made with: both models, and the user's words (other words: analyse again)."""
    model_names = (SoundTagger.model_name, ClapModel.model_name)
    own_words = get_own_words()
    if not own_words:
        return model_names
    words_signature = hashlib.sha1("\n".join(own_words).encode("utf-8")).hexdigest()[:_WORDS_SIGNATURE_LENGTH]
    return (*model_names, f"words-{words_signature}")


def get_sound_tags(analysis: SoundAnalysis | None, fusion_settings: FusionSettings) -> list[str]:
    """The tags of an analysed sound ([] when not analysed)."""
    if analysis is None:
        return []
    return choose_tags(analysis.tagger_scores, analysis.clap_scores, fusion_settings)
