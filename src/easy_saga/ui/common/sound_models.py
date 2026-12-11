"""The sound library's models (CED and CLAP), shared by the whole app and loaded on their first use.

The vectors of CLAP's words are kept in their own cache file (app data folder), so the 527 AudioSet labels and the
user's words are turned into vectors once on this computer, not at each analysis.
"""

from dataclasses import dataclass
from pathlib import Path


from easy_saga.core.application.sound_library.file_name_words import NameWords
from easy_saga.core.application.sound_library.library_scan import LibrarySound, SoundAnalysis
from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.model_files import (
    CED_SOUND_MODEL,
    CLAP_SOUND_MODEL,
    SOUND_MODELS,
    get_model_folder,
    is_model_downloaded,
)
from easy_saga.ml.model_result_cache import CachingTextEmbedder, ModelResultCache
from easy_saga.ml.sound_analysis import analyze_sound
from easy_saga.ml.sound_tagger import SoundTagger
from easy_saga.ui.common.ai_models import get_cpu_thread_count, get_models_folder
from easy_saga.ui.common.app_folders import get_app_data_folder

_WORD_CACHE_FILE_NAME = "sound_library/clap_words_cache.json"


@dataclass(frozen=True)
class SoundModels:
    """The sound library's models, loaded once: the tagger (CED), CLAP, the word embedder and its cache."""

    tagger: SoundTagger
    clap_model: ClapModel
    word_embedder: CachingTextEmbedder
    word_cache: ModelResultCache


_shared_sound_models: dict[tuple[Path, int], SoundModels] = {}


def are_sound_models_downloaded() -> bool:
    """True when every sound model is on disk."""
    return all(is_model_downloaded(model_spec, get_models_folder()) for model_spec in SOUND_MODELS)


def get_shared_sound_models() -> SoundModels:
    """The models, created once per models folder and number of cores (they load their weights on first use)."""
    models_key = (get_models_folder(), get_cpu_thread_count())
    if models_key not in _shared_sound_models:
        models_folder, cpu_thread_count = models_key
        clap_model = ClapModel(get_model_folder(CLAP_SOUND_MODEL, models_folder), cpu_thread_count)
        word_cache = ModelResultCache(get_app_data_folder() / _WORD_CACHE_FILE_NAME)
        _shared_sound_models[models_key] = SoundModels(
            tagger=SoundTagger(get_model_folder(CED_SOUND_MODEL, models_folder), cpu_thread_count),
            clap_model=clap_model,
            word_embedder=CachingTextEmbedder(clap_model, word_cache),
            word_cache=word_cache,
        )
    return _shared_sound_models[models_key]


def analyze_library_sound(
    sound: LibrarySound,
    name_words: NameWords,
    sound_models: SoundModels,
    own_words: tuple[str, ...],
    model_names: tuple[str, ...],
) -> SoundAnalysis:
    """Background task: both models on one sound of the library, checked against its name (the word vectors are
    saved when new)."""
    vocabulary = [*sound_models.tagger.get_labels(), *own_words]
    name_texts = list(dict.fromkeys([*name_words.words, name_words.phrase] if name_words.phrase else name_words.words))
    model_scores = analyze_sound(
        sound.path, sound_models.tagger, sound_models.clap_model, sound_models.word_embedder, vocabulary, name_texts
    )
    sound_models.word_cache.save()
    return SoundAnalysis(
        model_names=model_names,
        tagger_scores=model_scores.tagger_scores,
        clap_scores=model_scores.clap_scores,
        clap_vector=tuple(model_scores.clap_vector),
        duration_seconds=model_scores.duration_seconds,
        name_words=name_words.words,
        name_label_scores=model_scores.name_label_scores,
    )
