"""The saved list of the sound library: its folders, their subfolders and sounds, and each sound's analysis.

One JSON file (in the app data folder). It lets the window show the library at once when it opens, and it is where
"already analysed" is decided: a new scan keeps the analysis of every sound whose file is unchanged (same size and
modification time); a changed file loses it, a gone file is dropped with it. The user's tag corrections and volume
changes are kept by path, even when the file changed.

The CLAP vector of a sound (512 values) is saved as base64 float16 (about 1.4 kB per sound instead of ~4 kB).
A file that cannot be read gives an empty library (the folders are scanned again).
"""

import base64
import dataclasses
import json
import logging
from pathlib import Path

import numpy

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound, SoundAnalysis
from easy_saga.core.application.sound_library.tag_corrections import TagCorrection

_logger = logging.getLogger(__name__)
_INDEX_VERSION = 1
_SCORE_DECIMALS = 4


def save_library_index(index_path: Path, library_folders: list[LibraryFolder]) -> None:
    """Write the library list (folders in this order) to `index_path`, through a temporary file."""
    index_content = {"version": _INDEX_VERSION, "library_folders": [_folder_to_json(f) for f in library_folders]}
    index_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = index_path.with_name(index_path.name + ".tmp")
    temporary_path.write_text(json.dumps(index_content, ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(index_path)


def load_library_index(index_path: Path) -> list[LibraryFolder]:
    """The saved library folders, or [] when the file is missing, unreadable or of another version."""
    if not index_path.is_file():
        return []
    try:
        index_content = json.loads(index_path.read_text(encoding="utf-8"))
        if index_content.get("version") != _INDEX_VERSION:
            return []
        return [_folder_from_json(folder_json) for folder_json in index_content["library_folders"]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        _logger.warning("Cannot read the sound library list %s: %s", index_path, error)
        return []


def merge_scan(scanned_folder: LibraryFolder, saved_folder: LibraryFolder | None) -> LibraryFolder:
    """The new scan, with the saved analysis of every sound whose file did not change (the scan is changed)."""
    if saved_folder is None:
        return scanned_folder
    saved_sounds = {
        sound.path: sound
        for sound in saved_folder.list_all_audio_files()
        if sound.analysis is not None or sound.correction is not None or sound.gain_passages
    }
    for folder in _list_folders(scanned_folder):
        folder.audio_files = [_keep_saved_analysis(sound, saved_sounds.get(sound.path)) for sound in folder.audio_files]
    return scanned_folder


def needs_analysis(sound: LibrarySound, model_names: tuple[str, ...]) -> bool:
    """Not analysed yet, or analysed by other models."""
    return sound.analysis is None or sound.analysis.model_names != model_names


def set_sound_gain(
    library_folder: LibraryFolder, sound_path: Path, gain_passages: tuple[tuple[float, float, float], ...]
) -> bool:
    """Store the volume changes made in the player in the sound's entry; False if the sound is not listed."""
    for folder in _list_folders(library_folder):
        for sound_index, sound in enumerate(folder.audio_files):
            if sound.path == sound_path:
                folder.audio_files[sound_index] = dataclasses.replace(sound, gain_passages=gain_passages)
                return True
    return False


def set_sound_correction(library_folder: LibraryFolder, sound_path: Path, correction: TagCorrection | None) -> bool:
    """Store the user's correction in the sound's entry (None: forget it); False if the sound is not listed."""
    for folder in _list_folders(library_folder):
        for sound_index, sound in enumerate(folder.audio_files):
            if sound.path == sound_path:
                folder.audio_files[sound_index] = dataclasses.replace(sound, correction=correction)
                return True
    return False


def set_sound_analysis(library_folder: LibraryFolder, analysed_sound: LibrarySound, analysis: SoundAnalysis) -> bool:
    """Store the analysis in the sound's entry; False if the file is no longer listed or changed since its scan."""
    for folder in _list_folders(library_folder):
        for sound_index, sound in enumerate(folder.audio_files):
            if sound.is_same_file_as(analysed_sound):
                folder.audio_files[sound_index] = dataclasses.replace(sound, analysis=analysis)
                return True
    return False


def _keep_saved_analysis(scanned_sound: LibrarySound, saved_sound: LibrarySound | None) -> LibrarySound:
    if saved_sound is None:
        return scanned_sound
    is_unchanged = saved_sound.is_same_file_as(scanned_sound)
    return dataclasses.replace(
        scanned_sound,
        analysis=saved_sound.analysis if is_unchanged else None,
        correction=saved_sound.correction,
        gain_passages=saved_sound.gain_passages,
    )


def _list_folders(library_folder: LibraryFolder) -> list[LibraryFolder]:
    """The folder and every folder below it."""
    folders = [library_folder]
    for subfolder in library_folder.subfolders:
        folders.extend(_list_folders(subfolder))
    return folders


def _folder_to_json(folder: LibraryFolder) -> dict:
    return {
        "path": str(folder.path),
        "sounds": [_sound_to_json(sound) for sound in folder.audio_files],
        "subfolders": [_folder_to_json(subfolder) for subfolder in folder.subfolders],
    }


def _folder_from_json(folder_json: dict) -> LibraryFolder:
    folder_path = Path(folder_json["path"])
    return LibraryFolder(
        folder_path,
        [_sound_from_json(sound_json, folder_path) for sound_json in folder_json["sounds"]],
        [_folder_from_json(subfolder_json) for subfolder_json in folder_json["subfolders"]],
    )


def _sound_to_json(sound: LibrarySound) -> dict:
    sound_json = {"name": sound.path.name, "size": sound.size_bytes, "modified": sound.modified_seconds}
    if sound.analysis is not None:
        sound_json["analysis"] = _analysis_to_json(sound.analysis)
    if sound.correction is not None:
        sound_json["correction"] = {"added": list(sound.correction.added), "removed": list(sound.correction.removed)}
    if sound.gain_passages:
        sound_json["gain"] = [list(passage) for passage in sound.gain_passages]
    return sound_json


def _sound_from_json(sound_json: dict, folder_path: Path) -> LibrarySound:
    analysis_json = sound_json.get("analysis")
    correction_json = sound_json.get("correction")
    return LibrarySound(
        folder_path / sound_json["name"],
        sound_json["size"],
        sound_json["modified"],
        _analysis_from_json(analysis_json) if analysis_json is not None else None,
        TagCorrection(tuple(correction_json["added"]), tuple(correction_json["removed"])) if correction_json else None,
        tuple(tuple(passage) for passage in sound_json.get("gain", ())),
    )


def _analysis_to_json(analysis: SoundAnalysis) -> dict:
    vector_bytes = numpy.asarray(analysis.clap_vector, dtype=numpy.float16).tobytes()
    return {
        "models": list(analysis.model_names),
        "tagger": {label: round(score, _SCORE_DECIMALS) for label, score in analysis.tagger_scores.items()},
        "clap": {word: round(score, _SCORE_DECIMALS) for word, score in analysis.clap_scores.items()},
        "vector": base64.b64encode(vector_bytes).decode("ascii"),
        "duration": round(analysis.duration_seconds, 3),
        "name_words": list(analysis.name_words),
        "name_labels": {label: round(score, _SCORE_DECIMALS) for label, score in analysis.name_label_scores.items()},
    }


def _analysis_from_json(analysis_json: dict) -> SoundAnalysis:
    vector_values = numpy.frombuffer(base64.b64decode(analysis_json["vector"]), dtype=numpy.float16)
    return SoundAnalysis(
        model_names=tuple(analysis_json["models"]),
        tagger_scores=dict(analysis_json["tagger"]),
        clap_scores=dict(analysis_json["clap"]),
        clap_vector=tuple(float(value) for value in vector_values),
        duration_seconds=analysis_json["duration"],
        name_words=tuple(analysis_json.get("name_words", ())),  # absent in the analyses made before names counted
        name_label_scores=dict(analysis_json.get("name_labels", {})),
    )
