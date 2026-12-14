"""The app's AI models: where they are stored, whether the AI step is on, and the shared loaded models.

The models are loaded once (on their first use, in a background thread) and kept
in memory for the whole session, so only the first analysis waits for the loading.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QSettings

from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings
from easy_saga.core.episode.script.analysis.ai_type_refinement import TypeExample, refine_direction_types
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.ml.label_reranker import LabelReranker
from easy_saga.ml.model_files import (
    EMBEDDING_MODEL,
    CAMPPLUS_VOICES,
    LANGUAGE_MODEL_CHOICES,
    LIGHT_LANGUAGE_MODEL,
    MULTILINGUAL_SPEECH,
    SPEECH_MODEL_CHOICES,
    VOICE_MODEL_CHOICES,
    LanguageModelChoice,
    SpeechModelChoice,
    VoiceModelChoice,
    are_models_downloaded,
    get_model_folder,
    is_model_downloaded,
)
from easy_saga.ml.model_result_cache import CachingLabelReranker, CachingTextEmbedder, ModelResultCache
from easy_saga.ml.speech_transcriber import SpeechTranscriber
from easy_saga.ml.text_embedder import TextEmbedder
from easy_saga.ml.voice_embedder import VoiceEmbedder
from easy_saga.ui.common.app_folders import get_app_data_folder, get_app_local_data_folder

AI_ANALYSIS_ENABLED_SETTING = "ai/analysis_enabled"
LANGUAGE_MODEL_SETTING = "ai/language_model"  # key of the LanguageModelChoice (the local LLM)
SPEECH_MODEL_SETTING = "speech/model"  # key of the SpeechModelChoice used for the rushes
VOICE_MODEL_SETTING = "analysis/voice_model"  # key of the VoiceModelChoice that tells the voices of a rush apart
CPU_THREADS_SETTING = "analysis/cpu_threads"  # processor cores the rush analyses may use
AUTOMATIC_ANALYSIS_SETTING = "analysis/automatic"  # analyse a rush as soon as it is added
AUTOMATIC_COMPLETENESS_SETTING = "analysis/automatic_completeness"  # every rush shows its characters' completeness
PARTIAL_TAKE_PAUSE_SETTING = "analysis/partial_take_pause"  # seconds between two partial takes joined into one
SAID_ALIKE_SETTING = "analysis/said_alike_similarity"  # letters' similarity from which a clip is said alike
MODEL_SPEED_SETTING = "analysis/model_speed/{0}"  # per model key: [audio seconds, seconds it took] of the last rush
# Lets developers and tests use models stored elsewhere (e.g. a shared folder).
MODELS_FOLDER_ENVIRONMENT_VARIABLE = "EASY_SAGA_MODELS_FOLDER"
_AI_CACHE_FILE_NAME = "ai_cache.json"


@dataclass(frozen=True)
class SharedAiModels:
    """The models, wrapped with the cache of their answers."""

    text_embedder: CachingTextEmbedder
    label_reranker: CachingLabelReranker
    result_cache: ModelResultCache


# One set of models per folder and chosen LLM (normally a single one for the whole app).
_shared_models_by_folder: dict[tuple[Path, str], SharedAiModels] = {}
_shared_speech_transcribers_by_folder: dict[tuple[Path, int], SpeechTranscriber] = {}
_shared_voice_embedders: dict[tuple[Path, int], VoiceEmbedder] = {}


def get_models_folder() -> Path:
    """Folder where the models are downloaded (in the app's local data folder)."""
    custom_models_folder = os.environ.get(MODELS_FOLDER_ENVIRONMENT_VARIABLE)
    if custom_models_folder:
        return Path(custom_models_folder)
    return get_app_local_data_folder() / "models"


def are_ai_models_downloaded() -> bool:
    """True when the script analysis' AI models (with the chosen LLM) are on disk."""
    return are_models_downloaded(get_models_folder(), get_chosen_language_model().spec)


def get_chosen_language_model() -> LanguageModelChoice:
    """The local LLM the user chose (Tools ▸ AI analysis…; the light one by default)."""
    chosen_key = QSettings().value(LANGUAGE_MODEL_SETTING, LIGHT_LANGUAGE_MODEL.key)
    return next((choice for choice in LANGUAGE_MODEL_CHOICES if choice.key == chosen_key), LIGHT_LANGUAGE_MODEL)


def set_chosen_language_model(choice_key: str) -> None:
    """Save the chosen local LLM."""
    QSettings().setValue(LANGUAGE_MODEL_SETTING, choice_key)


def is_language_model_downloaded() -> bool:
    """True when the chosen local LLM is on disk."""
    return is_model_downloaded(get_chosen_language_model().spec, get_models_folder())


def count_processor_cores() -> int:
    """The number of processor cores (at least 1): the most threads an analysis may use."""
    return max(1, os.cpu_count() or 1)


def get_cpu_thread_count() -> int:
    """Processor cores the rush analyses may use (half of them by default: the computer stays usable)."""
    default_count = max(1, count_processor_cores() // 2)
    chosen_count = QSettings().value(CPU_THREADS_SETTING, default_count, type=int)
    return min(max(chosen_count, 1), count_processor_cores())


def set_cpu_thread_count(thread_count: int) -> None:
    """Save how many threads the analyses use."""
    QSettings().setValue(CPU_THREADS_SETTING, thread_count)


def is_automatic_analysis_enabled() -> bool:
    """New rushes are analysed as soon as they are added; off (the default), only when the user clicks Analyse."""
    return QSettings().value(AUTOMATIC_ANALYSIS_SETTING, False, type=bool)


def set_automatic_analysis_enabled(is_enabled: bool) -> None:
    """Save whether each rush added is analysed at once."""
    QSettings().setValue(AUTOMATIC_ANALYSIS_SETTING, is_enabled)


def get_automatic_analysis_text() -> str:
    """The setting's name, the same in Tools > Rush analysis… and in the Rushes tab."""
    return QCoreApplication.translate("AutomaticAnalysis", "Analyse new rushes automatically")


def is_automatic_completeness_enabled() -> bool:
    """Every rush shows its characters' completeness; off (the default), a rush shows it once its Analyse
    completeness button is clicked."""
    return QSettings().value(AUTOMATIC_COMPLETENESS_SETTING, False, type=bool)


def set_automatic_completeness_enabled(is_enabled: bool) -> None:
    """Save whether each rush shows its completeness at once."""
    QSettings().setValue(AUTOMATIC_COMPLETENESS_SETTING, is_enabled)


def get_matching_settings() -> MatchingSettings:
    """What the user adjusted in the linking of the clips to the dialogs (the defaults otherwise)."""
    settings, defaults = QSettings(), MatchingSettings()
    return MatchingSettings(
        partial_take_largest_pause_seconds=settings.value(
            PARTIAL_TAKE_PAUSE_SETTING, defaults.partial_take_largest_pause_seconds, type=float
        ),
        said_alike_letter_similarity=settings.value(
            SAID_ALIKE_SETTING, defaults.said_alike_letter_similarity, type=float
        ),
    )


def set_matching_settings(matching_settings: MatchingSettings) -> None:
    """Save the user's matching settings (partial take pause, said alike similarity)."""
    settings = QSettings()
    settings.setValue(PARTIAL_TAKE_PAUSE_SETTING, matching_settings.partial_take_largest_pause_seconds)
    settings.setValue(SAID_ALIKE_SETTING, matching_settings.said_alike_letter_similarity)


def get_automatic_completeness_text() -> str:
    """The translated name of the automatic completeness choice."""
    return QCoreApplication.translate("AutomaticAnalysis", "Analyse completeness automatically")


def get_automatic_completeness_tooltip() -> str:
    """The translated tooltip of the automatic completeness choice."""
    return QCoreApplication.translate(
        "AutomaticAnalysis",
        "On: every rush shows how much of its characters is recorded. Off: click Analyse completeness on a rush",
    )


def get_automatic_analysis_tooltip() -> str:
    """The translated tooltip of the automatic analysis choice."""
    return QCoreApplication.translate(
        "AutomaticAnalysis",
        "On: each rush added is transcribed and its voices found. Off: click Analyse on a rush",
    )


@dataclass(frozen=True)
class MeasuredSpeed:
    """How long a model took on this computer for the last rush it analysed."""

    audio_seconds: float
    elapsed_seconds: float


def record_model_speed(choice_key: str, measured_speed: MeasuredSpeed) -> None:
    # Plain floats: numpy floats (summed segment times) would be pickled, and QSettings cannot read them back.
    """Save how fast a speech model went on this computer, to estimate the next analyses."""
    QSettings().setValue(
        MODEL_SPEED_SETTING.format(choice_key),
        [float(measured_speed.audio_seconds), float(measured_speed.elapsed_seconds)],
    )


def get_model_speed(choice_key: str) -> MeasuredSpeed | None:
    """The speed measured for the model on this computer, or None before its first rush."""
    setting_key = MODEL_SPEED_SETTING.format(choice_key)
    try:
        saved_value = QSettings().value(setting_key)
    except RuntimeError:  # a value saved as Python objects by an older version: forget it, the next rush measures again
        QSettings().remove(setting_key)
        return None
    try:
        audio_seconds, elapsed_seconds = (float(number) for number in saved_value)
    except (TypeError, ValueError):  # never measured, or an unreadable value
        return None
    return MeasuredSpeed(audio_seconds, elapsed_seconds)


def get_chosen_speech_model() -> SpeechModelChoice:
    """The speech-to-text model the user chose for the rushes (Tools > Rush analysis…; multilingual by default)."""
    chosen_key = QSettings().value(SPEECH_MODEL_SETTING, MULTILINGUAL_SPEECH.key)
    return next((choice for choice in SPEECH_MODEL_CHOICES if choice.key == chosen_key), MULTILINGUAL_SPEECH)


def set_chosen_speech_model(choice_key: str) -> None:
    """Save the chosen speech-to-text model."""
    QSettings().setValue(SPEECH_MODEL_SETTING, choice_key)


def is_speech_model_downloaded() -> bool:
    """True when the chosen speech-to-text model is ready (it is downloaded from Tools > Rush analysis…)."""
    return is_model_downloaded(get_chosen_speech_model().spec, get_models_folder())


def get_shared_speech_transcriber() -> SpeechTranscriber:
    """The chosen speech-to-text model, created once per model and number of cores (it loads on first use)."""
    chosen_model = get_chosen_speech_model()
    model_folder = get_model_folder(chosen_model.spec, get_models_folder())
    thread_count = get_cpu_thread_count()
    transcriber_key = (model_folder, thread_count)
    if transcriber_key not in _shared_speech_transcribers_by_folder:
        _shared_speech_transcribers_by_folder[transcriber_key] = SpeechTranscriber(
            model_folder, chosen_model.forced_language, thread_count
        )
    return _shared_speech_transcribers_by_folder[transcriber_key]


def get_chosen_voice_model() -> VoiceModelChoice:
    """The voice model the user chose (Tools > Rush analysis…; CAM++ by default)."""
    chosen_key = QSettings().value(VOICE_MODEL_SETTING, CAMPPLUS_VOICES.key)
    return next((choice for choice in VOICE_MODEL_CHOICES if choice.key == chosen_key), CAMPPLUS_VOICES)


def set_chosen_voice_model(choice_key: str) -> None:
    """Save the chosen voice model."""
    QSettings().setValue(VOICE_MODEL_SETTING, choice_key)


def is_voice_model_downloaded() -> bool:
    """True when the chosen voice model is on disk."""
    return is_model_downloaded(get_chosen_voice_model().spec, get_models_folder())


def get_shared_voice_embedder() -> VoiceEmbedder:
    """The chosen voice model, created once per model and number of cores (it loads on first use)."""
    model_spec = get_chosen_voice_model().spec
    model_path = get_model_folder(model_spec, get_models_folder()) / model_spec.files[0].file_name
    embedder_key = (model_path, get_cpu_thread_count())
    if embedder_key not in _shared_voice_embedders:
        _shared_voice_embedders[embedder_key] = VoiceEmbedder(*embedder_key)
    return _shared_voice_embedders[embedder_key]


def is_ai_analysis_enabled() -> bool:
    """The user's choice (on by default); the AI only runs when the models are downloaded too."""
    return QSettings().value(AI_ANALYSIS_ENABLED_SETTING, True, type=bool)


def set_ai_analysis_enabled(is_enabled: bool) -> None:
    """Save whether the script analysis uses the AI models."""
    QSettings().setValue(AI_ANALYSIS_ENABLED_SETTING, is_enabled)


def get_shared_ai_models() -> SharedAiModels:
    """The models of the app with the chosen LLM, created once (they load their weights on first use)."""
    models_folder = get_models_folder()
    language_model = get_chosen_language_model().spec
    models_key = (models_folder, language_model.name)
    if models_key not in _shared_models_by_folder:
        # Another LLM chosen earlier: the same text model and cache file (one writer of the file).
        earlier_models = next(
            (models for (folder, _name), models in _shared_models_by_folder.items() if folder == models_folder), None
        )
        result_cache = (
            earlier_models.result_cache
            if earlier_models
            else ModelResultCache(get_app_data_folder() / _AI_CACHE_FILE_NAME)
        )
        text_embedder = (
            earlier_models.text_embedder
            if earlier_models
            else CachingTextEmbedder(TextEmbedder(get_model_folder(EMBEDDING_MODEL, models_folder)), result_cache)
        )
        _shared_models_by_folder[models_key] = SharedAiModels(
            text_embedder=text_embedder,
            label_reranker=CachingLabelReranker(
                LabelReranker(get_model_folder(language_model, models_folder)), result_cache
            ),
            result_cache=result_cache,
        )
    return _shared_models_by_folder[models_key]


def get_text_embedder_maker() -> Callable[[], TextEmbedder] | None:
    """How to build the text model in another process (Finish's alignment), or None when it is not downloaded."""
    if not is_model_downloaded(EMBEDDING_MODEL, get_models_folder()):
        return None
    return partial(TextEmbedder, get_model_folder(EMBEDDING_MODEL, get_models_folder()))


def get_shared_text_embedder() -> Callable[[list[str]], list[list[float]]] | None:
    """The text model's embedding (cached answers), or None when it is not downloaded."""
    if not is_model_downloaded(EMBEDDING_MODEL, get_models_folder()):
        return None
    return get_shared_ai_models().text_embedder.embed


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
