"""The sound analysis settings, kept per computer in QSettings (Tools ▸ Sound analysis…): how both models' answers
are combined into tags, how many tags at most, the user's own words (CLAP may tag a sound with any of them) and the
user's glossary (their file names' words in English, added to the built-in one); and where the library's index
is saved (`get_library_index_path`).

Changing the mode, the weight or the number of tags only recomputes the tags from the saved scores; changing the
words or the glossary makes the sounds to be analysed again (`get_analysis_model_names`), as CLAP must compare them
with each sound.
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QSettings

from easy_saga.core.application.sound_library.sound_glossary import load_built_in_glossary, parse_user_glossary
from easy_saga.core.application.sound_library.sound_tag_fusion import (
    DEFAULT_MAX_TAGS,
    DEFAULT_TAGGER_WEIGHT,
    FusionMode,
    FusionSettings,
)
from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.sound_tagger import SoundTagger
from easy_saga.ui.common.app_folders import get_app_data_folder

LIBRARY_INDEX_FILE_NAME = "sound_library/library_index.json"  # in the app's data folder
FUSION_MODE_SETTING = "sound_library/fusion_mode"
TAGGER_WEIGHT_SETTING = "sound_library/tagger_weight"
MAX_TAGS_SETTING = "sound_library/max_tags"
OWN_WORDS_SETTING = "sound_library/own_words"  # comma-separated words
GLOSSARY_SETTING = "sound_library/glossary"  # lines "word = english words"
# Bumped when what an analysis holds changes: every sound is analysed again once.
_ANALYSIS_VERSION = "names-v1"
_WORDS_SIGNATURE_LENGTH = 8


def get_fusion_settings() -> FusionSettings:
    """The saved fusion of the two sound models' tags, with the user's own words."""
    saved_mode = QSettings().value(FUSION_MODE_SETTING, FusionMode.CASCADE.value)
    fusion_mode = next((mode for mode in FusionMode if mode.value == saved_mode), FusionMode.CASCADE)
    return FusionSettings(
        mode=fusion_mode,
        tagger_weight=QSettings().value(TAGGER_WEIGHT_SETTING, DEFAULT_TAGGER_WEIGHT, type=float),
        max_tags=QSettings().value(MAX_TAGS_SETTING, DEFAULT_MAX_TAGS, type=int),
        own_words=get_own_words(),
    )


def set_fusion_settings(fusion_mode: FusionMode, tagger_weight: float, max_tags: int) -> None:
    """Save the fusion of the two sound models' tags."""
    QSettings().setValue(FUSION_MODE_SETTING, fusion_mode.value)
    QSettings().setValue(TAGGER_WEIGHT_SETTING, tagger_weight)
    QSettings().setValue(MAX_TAGS_SETTING, max_tags)


def get_own_words() -> tuple[str, ...]:
    """The user's words, each once, in their order (blank ones dropped)."""
    saved_text = QSettings().value(OWN_WORDS_SETTING, "")
    return tuple(dict.fromkeys(word.strip() for word in saved_text.split(",") if word.strip()))


def set_own_words(words_text: str) -> None:
    """Save the user's own words for the sound tags."""
    QSettings().setValue(OWN_WORDS_SETTING, words_text)


def get_glossary_text() -> str:
    """The user's glossary as typed (French word = English word, one per line)."""
    return QSettings().value(GLOSSARY_SETTING, "")


def set_glossary_text(glossary_text: str) -> None:
    """Save the user's glossary as typed."""
    QSettings().setValue(GLOSSARY_SETTING, glossary_text)


def get_user_glossary() -> dict[str, str]:
    """The user's glossary: each French word with its English word."""
    return parse_user_glossary(get_glossary_text())


def get_analysis_model_names() -> tuple[str, ...]:
    """What an analysis was made with: both models, what an analysis holds, the built-in glossary, and the user's words
    and glossary (other ones: analyse again, as the names' words come from them)."""
    model_names = (SoundTagger.model_name, ClapModel.model_name, _ANALYSIS_VERSION, _sign_built_in_glossary())
    own_words = get_own_words()
    if own_words:
        model_names += (f"words-{_sign(chr(10).join(own_words))}",)
    user_glossary = get_user_glossary()
    if user_glossary:
        model_names += (f"glossary-{_sign(repr(sorted(user_glossary.items())))}",)
    return model_names


@lru_cache(maxsize=1)
def _sign_built_in_glossary() -> str:
    return f"built-in-{_sign(repr(sorted(load_built_in_glossary().items())))}"


def _sign(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:_WORDS_SIGNATURE_LENGTH]


def get_library_index_path() -> Path:
    """The sound library's saved list (folders, sounds, analyses), read by the library and the Sound design tab."""
    return get_app_data_folder() / LIBRARY_INDEX_FILE_NAME
