"""Check the finished episode's subtitles on real episodes: speech to text, then the alignment with the script.

    .venv/bin/python scripts/check_finish_alignment.py <cache_folder> <audio> <script> [<audio> <script> …]
        [--models-folder FOLDER] [--show added,moved,removed]

Each audio is transcribed once with the large multilingual Whisper, without the voice filter (as the app does), its lines kept in
<cache_folder>/<audio name>.srt; the next runs only align. Prints how many dialogs are linked in order, moved, cut, and
how many heard lines were added, then the lines of the statuses asked for: to tune config/finish.toml.
"""

import argparse
import os
import sys
import time
from collections import Counter
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment, read_srt, write_srt
from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.episode.finish.finish_script_items import list_finish_items
from easy_saga.core.episode.finish.transcript_alignment import AlignmentStatus, align_transcript
from easy_saga.core.episode.script.analysis.script_analyzer import analyze_script
from easy_saga.ml.model_files import MULTILINGUAL_SPEECH, get_model_folder
from easy_saga.ml.speech_transcriber import SpeechTranscriber

DEFAULT_MODELS_FOLDER = (
    Path.home() / "Library" / "Application Support" / "EasySaga" / "Easy Saga MP3 Creator" / "models"
)


def main() -> int:
    arguments = _parse_arguments()
    cache_folder = Path(arguments.cache_folder)
    cache_folder.mkdir(parents=True, exist_ok=True)
    shown_statuses = {AlignmentStatus(name) for name in arguments.show.split(",") if name}
    pairs = list(zip(arguments.files[0::2], arguments.files[1::2]))
    for audio_path, script_path in pairs:
        segments = _read_or_transcribe(Path(audio_path), cache_folder, Path(arguments.models_folder))
        _check_alignment(Path(audio_path), Path(script_path), segments, shown_statuses)
    return 0


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cache_folder")
    parser.add_argument("files", nargs="+", help="audio and script, in pairs")
    parser.add_argument("--models-folder", default=os.environ.get("EASY_SAGA_MODELS_FOLDER", DEFAULT_MODELS_FOLDER))
    parser.add_argument("--show", default="", help="statuses whose lines are printed: matched,moved,added,removed")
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
    audio_path: Path, script_path: Path, segments: tuple[SubtitleSegment, ...], shown_statuses: set[AlignmentStatus]
) -> None:
    items = list_finish_items(analyze_script(script_path))
    start_time = time.monotonic()
    lines = align_transcript(items, segments, get_configuration().finish.alignment)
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


if __name__ == "__main__":
    sys.exit(main())
