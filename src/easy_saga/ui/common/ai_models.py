"""The app's AI models: where they are stored, whether the AI step is on, and the shared loaded models.

The models are loaded once (on their first use, in a background thread) and kept
in memory for the whole session, so only the first analysis waits for the loading.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

from easy_saga.core.episode.script.analysis.ai_type_refinement import TypeExample, refine_direction_types
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.ml.label_reranker import LabelReranker
from easy_saga.ml.model_files import (
    EMBEDDING_MODEL,
    LABEL_MODEL,
    SPEECH_MODEL,
    are_models_downloaded,
    get_model_folder,
    is_model_downloaded,
)
from easy_saga.ml.model_result_cache import CachingLabelReranker, CachingTextEmbedder, ModelResultCache
from easy_saga.ml.speech_transcriber import SpeechTranscriber
from easy_saga.ml.text_embedder import TextEmbedder

AI_ANALYSIS_ENABLED_SETTING = "ai/analysis_enabled"
# Lets developers and tests use models stored elsewhere (e.g. a shared folder).
MODELS_FOLDER_ENVIRONMENT_VARIABLE = "EASY_SAGA_MODELS_FOLDER"
_AI_CACHE_FILE_NAME = "ai_cache.json"


@dataclass(frozen=True)
class SharedAiModels:
    """The models, wrapped with the cache of their answers."""

    text_embedder: CachingTextEmbedder
    label_reranker: CachingLabelReranker
    result_cache: ModelResultCache


# One set of models per folder (normally a single one for the whole app).
_shared_models_by_folder: dict[Path, SharedAiModels] = {}
_shared_speech_transcribers_by_folder: dict[Path, SpeechTranscriber] = {}


def get_models_folder() -> Path:
    """Folder where the models are downloaded (in the app data folder)."""
    custom_models_folder = os.environ.get(MODELS_FOLDER_ENVIRONMENT_VARIABLE)
    if custom_models_folder:
        return Path(custom_models_folder)
    return _get_app_data_folder() / "models"


def are_ai_models_downloaded() -> bool:
    return are_models_downloaded(get_models_folder())


def is_speech_model_downloaded() -> bool:
    """The speech-to-text model of the rushes (downloaded on its own, from the Rushes tab)."""
    return is_model_downloaded(SPEECH_MODEL, get_models_folder())


def get_shared_speech_transcriber() -> SpeechTranscriber:
    """The speech-to-text of the app, created once (it loads its model on the first transcription)."""
    models_folder = get_models_folder()
    if models_folder not in _shared_speech_transcribers_by_folder:
        _shared_speech_transcribers_by_folder[models_folder] = SpeechTranscriber(
            get_model_folder(SPEECH_MODEL, models_folder)
        )
    return _shared_speech_transcribers_by_folder[models_folder]


def is_ai_analysis_enabled() -> bool:
    """The user's choice (on by default); the AI only runs when the models are downloaded too."""
    return QSettings().value(AI_ANALYSIS_ENABLED_SETTING, True, type=bool)


def set_ai_analysis_enabled(is_enabled: bool) -> None:
    QSettings().setValue(AI_ANALYSIS_ENABLED_SETTING, is_enabled)


def get_shared_ai_models() -> SharedAiModels:
    """The models of the app, created once (they load their weights on first use)."""
    models_folder = get_models_folder()
    if models_folder not in _shared_models_by_folder:
        result_cache = ModelResultCache(_get_app_data_folder() / _AI_CACHE_FILE_NAME)
        _shared_models_by_folder[models_folder] = SharedAiModels(
            text_embedder=CachingTextEmbedder(
                TextEmbedder(get_model_folder(EMBEDDING_MODEL, models_folder)), result_cache
            ),
            label_reranker=CachingLabelReranker(
                LabelReranker(get_model_folder(LABEL_MODEL, models_folder)), result_cache
            ),
            result_cache=result_cache,
        )
    return _shared_models_by_folder[models_folder]


def run_ai_type_refinement(
    analyzed_script: AnalyzedScript,
    shared_models: SharedAiModels,
    user_examples: tuple[TypeExample, ...],
    on_progress: Callable[[int, int], None],
    is_cancelled: Callable[[], bool],
) -> AnalyzedScript:
    """Background task: retype the uncertain directions, then save the new model answers."""
    refined_script = refine_direction_types(
        analyzed_script,
        shared_models.text_embedder,
        shared_models.label_reranker,
        user_examples,
        on_progress,
        is_cancelled,
    )
    shared_models.result_cache.save()
    return refined_script


def _get_app_data_folder() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
