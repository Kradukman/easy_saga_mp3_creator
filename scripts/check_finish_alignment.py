"""Check the finished episode's subtitles on real episodes: speech to text, then the alignment with the script.

    .venv/bin/python scripts/check_finish_alignment.py <cache_folder> <audio> <script> [<audio> <script> …]
        [--models-folder FOLDER] [--show added,moved,removed,varied] [--sounds] [--voices] [--meaning]

Each audio is transcribed once with the large multilingual Whisper, without the voice filter (as the app does),
its lines kept in <cache_folder>/<audio name>.srt; the next runs only align. Prints how many dialogs are linked in
order, moved, cut, and how many heard lines were added, then the lines of the statuses asked for: to tune
config/finish.toml. With --sounds, the whole analysis runs (the sounds listened for with CLAP, as the app does) and
the sounds' rows are printed. With --voices, each line's voice (CAM++, as the app does by default, kept in
<cache_folder>/<audio name>.voices.npz) says who speaks: the analysis is run with them and the rows of the lines not in
the script are printed with the character found. With --meaning, the text model (multilingual-e5-small) finds the
dialogs said in other words (variations), as the app does when it is downloaded: --show varied prints them.
"""

import argparse
import os
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path

import numpy
from PySide6.QtCore import QCoreApplication

from easy_saga.app import APPLICATION_NAME, ORGANIZATION_NAME
from easy_saga.audio.srt_file import SubtitleSegment, read_srt, write_srt
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.final_analysis import align_transcript_with, analyze_final_episode
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.episode.finish.finish_script_items import list_finish_items
from easy_saga.core.episode.finish.heard_voices import HeardVoices, build_heard_voices
from easy_saga.core.episode.finish.sound_listening import ClapSoundScorer
from easy_saga.core.episode.finish.transcript_alignment import AlignmentStatus, align_transcript
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.ml.clap_model import ClapModel
from easy_saga.ml.model_files import (
    CAMPPLUS_VOICES,
    CLAP_SOUND_MODEL,
    EMBEDDING_MODEL,
    MULTILINGUAL_SPEECH,
    get_model_folder,
)
from easy_saga.ml.speech_transcriber import SpeechTranscriber
from easy_saga.ml.text_embedder import TextEmbedder
from easy_saga.ml.voice_embedder import VoiceEmbedder
from easy_saga.ui.common.ai_models import get_models_folder


def _get_app_models_folder() -> Path:
    """The folder the app downloads its models to on this system (EASY_SAGA_MODELS_FOLDER first, as in the app)."""
    QCoreApplication.setOrganizationName(ORGANIZATION_NAME)
    QCoreApplication.setApplicationName(APPLICATION_NAME)
    return get_models_folder()


def main() -> int:
    arguments = _parse_arguments()
    cache_folder = Path(arguments.cache_folder)
    cache_folder.mkdir(parents=True, exist_ok=True)
    shown_statuses = {AlignmentStatus(name) for name in arguments.show.split(",") if name}
    pairs = list(zip(arguments.files[0::2], arguments.files[1::2], strict=True))
    make_text_embedder = None
    if arguments.meaning:
        make_text_embedder = partial(TextEmbedder, get_model_folder(EMBEDDING_MODEL, Path(arguments.models_folder)))
    for audio_path, script_path in pairs:
        segments = _read_or_transcribe(Path(audio_path), cache_folder, Path(arguments.models_folder))
        _check_alignment(Path(audio_path), Path(script_path), segments, shown_statuses, make_text_embedder)
        if arguments.sounds:
            _check_sounds(Path(audio_path), Path(script_path), segments, Path(arguments.models_folder))
        if arguments.voices:
            models_folder = Path(arguments.models_folder)
            _check_voices(
                Path(audio_path), Path(script_path), segments, (cache_folder, models_folder), make_text_embedder
            )
    return 0


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cache_folder")
    parser.add_argument("files", nargs="+", help="audio and script, in pairs")
    parser.add_argument("--models-folder", default=str(_get_app_models_folder()))
    parser.add_argument("--show", default="", help="statuses whose lines are printed: matched,moved,added,removed")
    parser.add_argument("--sounds", action="store_true", help="place the sounds too, listened for with CLAP")
    parser.add_argument("--voices", action="store_true", help="find who speaks each line from its voice")
    parser.add_argument("--meaning", action="store_true", help="find the dialogs said in other words (text model)")
    return parser.parse_args()


def _read_or_transcribe(audio_path: Path, cache_folder: Path, models_folder: Path) -> tuple[SubtitleSegment, ...]:
    cached_path = cache_folder / f"{audio_path.name}.srt"
    if cached_path.exists():
        return read_srt(cached_path.read_text(encoding="utf-8"))
    model_folder = get_model_folder(MULTILINGUAL_SPEECH.spec, models_folder)
    transcriber = SpeechTranscriber(
        model_folder, MULTILINGUAL_SPEECH.forced_language, max(1, (os.cpu_count() or 2) // 2)
    )
    start_time = time.monotonic()
    _language, segments = transcriber.transcribe(
        audio_path, lambda _segment: None, _print_progress, lambda: False, is_voice_filtered=False
    )
    print(f"\n{audio_path.name}: transcribed in {time.monotonic() - start_time:.0f} s", flush=True)
    cached_path.write_text(write_srt(segments), encoding="utf-8")
    return segments


def _print_progress(percent_done: int) -> None:
    print(f"\r{percent_done} %", end="", flush=True)


def _check_alignment(
    audio_path: Path,
    script_path: Path,
    segments: tuple[SubtitleSegment, ...],
    shown_statuses: set[AlignmentStatus],
    make_text_embedder=None,
) -> None:
    items = list_finish_items(analyze_script(script_path))
    start_time = time.monotonic()
    embed_texts = make_text_embedder().embed if make_text_embedder is not None else None
    lines = align_transcript(items, segments, get_configuration().finish.alignment, embed_texts=embed_texts)
    elapsed_seconds = time.monotonic() - start_time
    counts = Counter(line.status.value for line in lines)
    print(
        f"\n=== {audio_path.name} × {script_path.name}: {len(segments)} heard lines, aligned in {elapsed_seconds:.1f} s"
    )
    print("    " + ", ".join(f"{status}: {count}" for status, count in sorted(counts.items())))
    for line in lines:
        if line.status in shown_statuses:
            item_text = items[line.item_order].spoken_text[:70] if line.item_order is not None else ""
            print(f"  {line.start_seconds:8.1f} {line.status.value:8} {line.similarity:.2f} | {line.heard_text[:70]}")
            if item_text:
                print(f"  {'':17} script | {item_text}")


def _check_sounds(
    audio_path: Path, script_path: Path, segments: tuple[SubtitleSegment, ...], models_folder: Path
) -> None:
    clap_model = ClapModel(get_model_folder(CLAP_SOUND_MODEL, models_folder), max(1, (os.cpu_count() or 2) // 2))
    scorer = ClapSoundScorer(audio_path, clap_model, clap_model, {}, get_configuration().finish.placement)
    transcript = RushTranscript(str(audio_path), "", 0, 0, segments)
    start_time = time.monotonic()
    subtitles = analyze_final_episode(
        transcript, analyze_script(script_path), scorer, FinalSubtitles(), align_lines=align_transcript_with
    )
    print(f"    sounds placed in {time.monotonic() - start_time:.0f} s")
    sound_rows = [row for row in subtitles.rows if row.status.value.startswith("sound")]
    print(
        "    "
        + ", ".join(f"{status}: {count}" for status, count in Counter(r.status.value for r in sound_rows).items())
    )
    for row in sound_rows:
        print(f"  {row.start_seconds:8.1f} {row.status.value:14} {row.similarity:.2f} | {row.build_shown_text()[:80]}")


def _check_voices(
    audio_path: Path,
    script_path: Path,
    segments: tuple[SubtitleSegment, ...],
    folders: tuple[Path, Path],
    make_text_embedder=None,
) -> None:
    cache_folder, models_folder = folders
    voices = _read_or_compute_voices(audio_path, segments, cache_folder, models_folder)
    transcript = RushTranscript(str(audio_path), "", 0, 0, segments)
    subtitles = analyze_final_episode(
        transcript, analyze_script(script_path), None, FinalSubtitles(), align_lines=align_transcript_with,
        heard_voices=voices, make_text_embedder=make_text_embedder,
    )  # fmt: skip
    voiced_counts = Counter(row.status.value for row in subtitles.rows if not row.status.value.startswith("sound"))
    print("    with the voices: " + ", ".join(f"{status}: {count}" for status, count in sorted(voiced_counts.items())))
    added_rows = [row for row in subtitles.rows if row.status.value == "added"]
    with_speaker = [row for row in added_rows if row.speaker]
    part_rows = [row for row in subtitles.rows if row.script_part is not None]
    print(f"    voices: {len(with_speaker)} of {len(added_rows)} added lines given a character, {len(part_rows)} parts")
    for row in added_rows[:40]:
        print(f"  {row.start_seconds:8.1f} {row.speaker or '?':16} | {row.heard_text[:80]}")


def _read_or_compute_voices(
    audio_path: Path, segments: tuple[SubtitleSegment, ...], cache_folder: Path, models_folder: Path
) -> HeardVoices:
    cached_path = cache_folder / f"{audio_path.name}.voices.npy"
    if cached_path.exists():
        return build_heard_voices(numpy.load(cached_path), segments, CAMPPLUS_VOICES.key)
    model_spec = CAMPPLUS_VOICES.spec
    embedder = VoiceEmbedder(get_model_folder(model_spec, models_folder) / model_spec.files[0].file_name, 4)
    start_time = time.monotonic()
    clip_times = [(segment.start_seconds, segment.end_seconds) for segment in segments]
    signatures = embedder.compute_signatures(audio_path, clip_times, _print_progress, lambda: False)
    print(f"\n{audio_path.name}: voices found in {time.monotonic() - start_time:.0f} s", flush=True)
    numpy.save(cached_path, signatures)
    return build_heard_voices(signatures, segments, CAMPPLUS_VOICES.key)


if __name__ == "__main__":
    sys.exit(main())
