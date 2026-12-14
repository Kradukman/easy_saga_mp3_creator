"""The AI model files: where they come from, where they are stored, and their download.

Models are never shipped with the app: they are downloaded once, after the user
agreed, into a models folder of the app data. Each file is checked with its
SHA-256 before use, so a partial or corrupted download is never loaded.
URLs are pinned to a fixed revision, so the checksums stay valid.
"""

import hashlib
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_DOWNLOAD_CHUNK_SIZE = 1024 * 1024
_DOWNLOAD_TIMEOUT_SECONDS = 30
_PARTIAL_DOWNLOAD_SUFFIX = ".part"


# The names of the models' files the wrappers open (`text_embedder.py`, `label_reranker.py`, `sound_tagger.py`,
# `clap_model.py`): written once, here, where the files are listed for download.
ONNX_MODEL_FILE_NAME = "model.onnx"
TOKENIZER_FILE_NAME = "tokenizer.json"
CED_MODEL_FILE_NAME = "model.int8.onnx"
CED_LABELS_FILE_NAME = "class_labels_indices.csv"
CLAP_AUDIO_MODEL_FILE_NAME = "audio_model.onnx"
CLAP_TEXT_MODEL_FILE_NAME = "text_model.onnx"


@dataclass(frozen=True)
class ModelFile:
    """One file of a model.

    Attributes:
        file_name: Name of the file in the model folder ("model.onnx").
        url: Where to download it.
        sha256: Expected SHA-256 checksum (hex).
        size_bytes: Expected size, used for the progress bar and a quick presence check.
    """

    file_name: str
    url: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class ModelSpec:
    """A model: the name of its folder and its files."""

    name: str
    files: tuple[ModelFile, ...]

    @property
    def size_bytes(self) -> int:
        """The download size of the model: all its files."""
        return sum(model_file.size_bytes for model_file in self.files)


@dataclass(frozen=True)
class SpeechModelChoice:
    """A speech-to-text model the user can choose for the rushes.

    Attributes:
        key: Saved in the settings ("multilingual", "english").
        spec: Its files.
        forced_language: The one language it knows ("en"), None when it detects the language per rush.
    """

    key: str
    spec: ModelSpec
    forced_language: str | None


class DownloadCancelledError(Exception):
    """The user cancelled the download."""


_E5_URL = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78"
_QWEN_URL = (
    "https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct/resolve/22942cb7d7ba4cc81bb4673549ca4d4614469b5e"
)
_LARGER_QWEN_URL = (
    "https://huggingface.co/onnx-community/Qwen2.5-1.5B-Instruct/resolve/d54957e3af1be04546436e874a60fe386041b244"
)

# Multilingual sentence embeddings (MIT license), int8: fast on any CPU, good in French.
EMBEDDING_MODEL = ModelSpec(
    "multilingual-e5-small-int8",
    (
        ModelFile(
            ONNX_MODEL_FILE_NAME,
            f"{_E5_URL}/onnx/model_int8.onnx",
            "4d24e2bc01a447951524466ef533e52944bf48509e6552810bcee1a2711cb02c",
            118054593,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_E5_URL}/tokenizer.json",
            "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
            17082730,
        ),
    ),
)
# Small multilingual instruction model (Apache-2.0 license), int8, used to re-rank labels.
LABEL_MODEL = ModelSpec(
    "qwen2.5-0.5b-instruct-int8",
    (
        ModelFile(
            ONNX_MODEL_FILE_NAME,
            f"{_QWEN_URL}/onnx/model_int8.onnx",
            "41834041ab1b29eff9fc592f1a29a1844133aea35832ea9fa91682be13016100",
            512096557,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_QWEN_URL}/tokenizer.json",
            "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
            7031673,
        ),
    ),
)
# The same family three times larger (Apache-2.0 license), int8: better French, about 3 times slower. Same tokenizer.
LARGER_LABEL_MODEL = ModelSpec(
    "qwen2.5-1.5b-instruct-int8",
    (
        ModelFile(
            ONNX_MODEL_FILE_NAME,
            f"{_LARGER_QWEN_URL}/onnx/model_int8.onnx",
            "ee8364373c6fb35644c67fd8127cbee6c3d98ac889f8bb32ea4ac04a29650787",
            1578954293,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_LARGER_QWEN_URL}/tokenizer.json",
            "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
            7031673,
        ),
    ),
)
ALL_MODELS = (EMBEDDING_MODEL, LABEL_MODEL)


@dataclass(frozen=True)
class LanguageModelChoice:
    """A local LLM the user can choose (Tools ▸ AI analysis…): it types the directions, translates the sound library's
    words and checks dictated sentences.

    Attributes:
        key: Saved in the settings ("light", "better").
        spec: Its files.
    """

    key: str
    spec: ModelSpec


LIGHT_LANGUAGE_MODEL = LanguageModelChoice("light", LABEL_MODEL)
BETTER_LANGUAGE_MODEL = LanguageModelChoice("better", LARGER_LABEL_MODEL)
LANGUAGE_MODEL_CHOICES = (LIGHT_LANGUAGE_MODEL, BETTER_LANGUAGE_MODEL)  # from light to accurate

_WHISPER_URL = (
    "https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
)
# Speech to text of the rushes (MIT license): Whisper large-v3-turbo in CTranslate2 format, run by faster-whisper
# (quantized to int8 when loaded). Not in ALL_MODELS: it is downloaded from the Rushes tab, only when needed.
SPEECH_MODEL = ModelSpec(
    "whisper-large-v3-turbo-ct2",
    (
        ModelFile(
            "model.bin",
            f"{_WHISPER_URL}/model.bin",
            "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da",
            1617884929,
        ),
        ModelFile(
            "config.json",
            f"{_WHISPER_URL}/config.json",
            "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e",
            2263,
        ),
        ModelFile(
            "preprocessor_config.json",
            f"{_WHISPER_URL}/preprocessor_config.json",
            "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
            340,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_WHISPER_URL}/tokenizer.json",
            "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd",
            2710337,
        ),
        ModelFile(
            "vocabulary.json",
            f"{_WHISPER_URL}/vocabulary.json",
            "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1",
            1068114,
        ),
    ),
)


def get_model_folder(model_spec: ModelSpec, models_folder: Path) -> Path:
    """Folder holding the files of this model."""
    return models_folder / model_spec.name


def is_model_downloaded(model_spec: ModelSpec, models_folder: Path) -> bool:
    """True when every file of the model is present with its expected size.

    The checksum was verified at download time; checking the size keeps this call instant.
    """
    model_folder = get_model_folder(model_spec, models_folder)
    for model_file in model_spec.files:
        file_path = model_folder / model_file.file_name
        if not file_path.is_file() or file_path.stat().st_size != model_file.size_bytes:
            return False
    return True


def are_models_downloaded(models_folder: Path, label_model: ModelSpec = LABEL_MODEL) -> bool:
    """True when the script analysis' AI models (the text model and `label_model`, the chosen LLM) are ready."""
    return all(is_model_downloaded(model_spec, models_folder) for model_spec in (EMBEDDING_MODEL, label_model))


def download_all_models(
    models_folder: Path, on_progress: Callable[[int, int], None], is_cancelled: Callable[[], bool]
) -> None:
    """Download every AI model of the app; progress is reported for all of them together.

    Same arguments and errors as `download_model`.
    """
    total_bytes = sum(model_spec.size_bytes for model_spec in ALL_MODELS)
    previous_models_bytes = 0
    for model_spec in ALL_MODELS:
        report_model_progress = _offset_progress(on_progress, previous_models_bytes, total_bytes)
        download_model(
            model_spec,
            models_folder,
            lambda done, _total, report=report_model_progress: report(done),  # this model's offset, bound now
            is_cancelled,
        )
        previous_models_bytes += model_spec.size_bytes


def download_model(
    model_spec: ModelSpec,
    models_folder: Path,
    on_progress: Callable[[int, int], None],
    is_cancelled: Callable[[], bool],
) -> None:
    """Download the missing files of a model, checking each one.

    Args:
        on_progress: Called with (downloaded bytes, total bytes of the model).
        is_cancelled: Checked between chunks; when True the download stops.

    Raises:
        DownloadCancelledError: The user cancelled (the partial file is removed).
        ValueError: A downloaded file has a wrong checksum (it is removed).
        OSError: Network or disk error.
    """
    model_folder = get_model_folder(model_spec, models_folder)
    model_folder.mkdir(parents=True, exist_ok=True)
    downloaded_bytes = 0
    for model_file in model_spec.files:
        file_path = model_folder / model_file.file_name
        if not (file_path.is_file() and file_path.stat().st_size == model_file.size_bytes):
            report_file_progress = _offset_progress(on_progress, downloaded_bytes, model_spec.size_bytes)
            download_file(model_file, file_path, report_file_progress, is_cancelled)
        downloaded_bytes += model_file.size_bytes
        on_progress(downloaded_bytes, model_spec.size_bytes)


def download_file(
    model_file: ModelFile,
    file_path: Path,
    on_progress: Callable[[int], None],
    is_cancelled: Callable[[], bool],
) -> None:
    """Download one file to "<name>.part", verify its checksum, then rename it to its final name."""
    partial_path = file_path.with_name(file_path.name + _PARTIAL_DOWNLOAD_SUFFIX)
    try:
        file_checksum = _download_to_file(model_file.url, partial_path, on_progress, is_cancelled)
        if file_checksum != model_file.sha256:
            raise ValueError(f"{model_file.file_name}: wrong checksum, the download is corrupted")
        partial_path.replace(file_path)
    finally:
        partial_path.unlink(missing_ok=True)


def _download_to_file(
    url: str, partial_path: Path, on_progress: Callable[[int], None], is_cancelled: Callable[[], bool]
) -> str:
    """Stream `url` into `partial_path`; return the SHA-256 of what was written."""
    file_checksum = hashlib.sha256()
    written_bytes = 0
    request = urllib.request.Request(url, headers={"User-Agent": "EasySaga"})
    with (
        urllib.request.urlopen(request, timeout=_DOWNLOAD_TIMEOUT_SECONDS) as response,
        partial_path.open("wb") as output_file,
    ):
        while chunk := response.read(_DOWNLOAD_CHUNK_SIZE):
            if is_cancelled():
                raise DownloadCancelledError()
            output_file.write(chunk)
            file_checksum.update(chunk)
            written_bytes += len(chunk)
            on_progress(written_bytes)
    return file_checksum.hexdigest()


def _offset_progress(
    on_progress: Callable[[int, int], None], already_downloaded_bytes: int, total_bytes: int
) -> Callable[[int], None]:
    """Turn the progress of one file into the progress of the whole model."""

    def report_progress(file_downloaded_bytes: int) -> None:
        on_progress(already_downloaded_bytes + file_downloaded_bytes, total_bytes)

    return report_progress


_DISTIL_WHISPER_URL = (
    "https://huggingface.co/distil-whisper/distil-large-v3.5-ct2/resolve/9793ccc07920e0f830e1dba0343efcdf0ef8c903"
)
# English speech to text (MIT license): Distil-Whisper distil-large-v3.5 in CTranslate2 format, English only,
# about 1.5x faster than large-v3-turbo and as accurate in English.
ENGLISH_SPEECH_MODEL = ModelSpec(
    "distil-whisper-large-v3.5-ct2",
    (
        ModelFile(
            "model.bin",
            f"{_DISTIL_WHISPER_URL}/model.bin",
            "c58b88b8585ffcd2135fddaaf421ce72cb223b32edea70d156aed1dea319a119",
            1512927867,
        ),
        ModelFile(
            "config.json",
            f"{_DISTIL_WHISPER_URL}/config.json",
            "90c55f775cc4e0bb17293d0bf12f96557a486f20dea886fabd8e6075a3588b21",
            2690,
        ),
        ModelFile(
            "preprocessor_config.json",
            f"{_DISTIL_WHISPER_URL}/preprocessor_config.json",
            "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
            340,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_DISTIL_WHISPER_URL}/tokenizer.json",
            "b3c8202bbf06d8ee4232c5984baa563784ac4737e2e7fdc42fa180200d3cfcdb",
            2480645,
        ),
        ModelFile(
            "vocabulary.json",
            f"{_DISTIL_WHISPER_URL}/vocabulary.json",
            "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1",
            1068114,
        ),
    ),
)
_WHISPER_SMALL_URL = (
    "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120"
)
# Light speech to text (MIT license): Whisper small, for older or slower computers (several times faster than
# large-v3-turbo, more mistakes on names and shouted lines).
SMALL_SPEECH_MODEL = ModelSpec(
    "whisper-small-ct2",
    (
        ModelFile(
            "model.bin",
            f"{_WHISPER_SMALL_URL}/model.bin",
            "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
            483546902,
        ),
        ModelFile(
            "config.json",
            f"{_WHISPER_SMALL_URL}/config.json",
            "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
            2370,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_WHISPER_SMALL_URL}/tokenizer.json",
            "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
            2203239,
        ),
        ModelFile(
            "vocabulary.txt",
            f"{_WHISPER_SMALL_URL}/vocabulary.txt",
            "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
            459861,
        ),
    ),
)
LIGHT_SPEECH = SpeechModelChoice("light", SMALL_SPEECH_MODEL, None)
MULTILINGUAL_SPEECH = SpeechModelChoice("multilingual", SPEECH_MODEL, None)
ENGLISH_SPEECH = SpeechModelChoice("english", ENGLISH_SPEECH_MODEL, "en")
SPEECH_MODEL_CHOICES = (LIGHT_SPEECH, MULTILINGUAL_SPEECH, ENGLISH_SPEECH)  # from light to accurate


@dataclass(frozen=True)
class VoiceModelChoice:
    """A voice signature model the user can choose to tell the voices of a rush apart.

    Attributes:
        key: Saved in the settings ("campplus", "eres2net").
        spec: Its file (one ONNX file, run by sherpa-onnx).
    """

    key: str
    spec: ModelSpec


# Voice signatures (speaker embeddings) of 3D-Speaker (Apache-2.0 license), trained on VoxCeleb, in the ONNX format of
# sherpa-onnx. Tested on a rush where the director reads the cues: CAM++ separates the two voices best.
_VOICE_MODELS_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models"
CAMPPLUS_VOICE_MODEL = ModelSpec(
    "3dspeaker-campplus-voxceleb",
    (
        ModelFile(
            ONNX_MODEL_FILE_NAME,
            f"{_VOICE_MODELS_URL}/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx",
            "98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5",
            29596979,
        ),
    ),
)
ERES2NET_VOICE_MODEL = ModelSpec(
    "3dspeaker-eres2net-voxceleb",
    (
        ModelFile(
            ONNX_MODEL_FILE_NAME,
            f"{_VOICE_MODELS_URL}/3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx",
            "c4947caf150b8502fdd75bbe4089b971ab1ec42e90ee3ba547faca2cde44d9ee",
            26485264,
        ),
    ),
)
CAMPPLUS_VOICES = VoiceModelChoice("campplus", CAMPPLUS_VOICE_MODEL)
ERES2NET_VOICES = VoiceModelChoice("eres2net", ERES2NET_VOICE_MODEL)
VOICE_MODEL_CHOICES = (CAMPPLUS_VOICES, ERES2NET_VOICES)

_CED_URL = (
    "https://huggingface.co/k2-fsa/sherpa-onnx-ced-small-audio-tagging-2024-04-19/resolve/"
    "afbf166bdf847d68f2adfe0c358be20d704c2289"
)
# Sound tagging of the sound library (Apache-2.0 license): CED small, trained on AudioSet (527 labels: "Thump",
# "Glass", "Rain"…), int8, run by sherpa-onnx. In place of PANNs, which has no ONNX build (it would need PyTorch).
CED_SOUND_MODEL = ModelSpec(
    "ced-small-audioset-int8",
    (
        ModelFile(
            CED_MODEL_FILE_NAME,
            f"{_CED_URL}/model.int8.onnx",
            "ccb9f661014c047e5878a140eda1d816b5579a9ac32a196f062240872e32f489",
            22626947,
        ),
        ModelFile(
            CED_LABELS_FILE_NAME,
            f"{_CED_URL}/class_labels_indices.csv",
            "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429",
            14675,
        ),
    ),
)
_CLAP_URL = "https://huggingface.co/Xenova/clap-htsat-unfused/resolve/c28f2883575e590e04d3146ff0713c2448d691ba"
# Sounds and words in one space (Apache-2.0 license): LAION CLAP (HTSAT, unfused), int8 ONNX. Tells how close a sound
# is to any word, so the sound library can also be tagged with the user's own words.
CLAP_SOUND_MODEL = ModelSpec(
    "clap-htsat-unfused-int8",
    (
        ModelFile(
            CLAP_AUDIO_MODEL_FILE_NAME,
            f"{_CLAP_URL}/onnx/audio_model_quantized.onnx",
            "3fcff2c8824e7bcb83a983f2a49edab3b60cbcf4872ac70efee517355173bd1f",
            34301667,
        ),
        ModelFile(
            CLAP_TEXT_MODEL_FILE_NAME,
            f"{_CLAP_URL}/onnx/text_model_quantized.onnx",
            "1a3df8b197e249816e08415fd040434c44762b2eea7eb7bf8a48a0f0bf3c14e5",
            126603263,
        ),
        ModelFile(
            TOKENIZER_FILE_NAME,
            f"{_CLAP_URL}/tokenizer.json",
            "dc239041d98de27ffc3975473a1a23e3db4c937b23c138c38bbc66588bd247e5",
            2108774,
        ),
    ),
)
SOUND_MODELS = (CED_SOUND_MODEL, CLAP_SOUND_MODEL)  # both are needed to analyse the sound library
