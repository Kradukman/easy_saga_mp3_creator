"""The finished episode's subtitles computed from its transcript and the script, in one call (run in the background).

The steps: the script's items (`finish_script_items`) → the heard lines linked to the dialogs (`transcript_alignment`)
→ the sounds placed (`non_spoken_placement`) → the rows (`final_subtitles`), the user's earlier edits and checks kept.
Its signature says what it was computed from: an episode opened again with the same audio, script, rules and
sound models is not analysed again.
"""

import hashlib
from collections.abc import Callable, Sequence

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration, set_configuration
from easy_saga.core.common.configuration.sections import Configuration
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, build_subtitle_rows, merge_user_edits
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, list_finish_items
from easy_saga.core.episode.finish.non_spoken_placement import SoundScorer, place_sounds
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, align_transcript
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript

LinesAligner = Callable[[Configuration, Sequence[FinishScriptItem], Sequence[SubtitleSegment]], tuple[AlignedLine, ...]]


def compute_final_signature(
    transcript: RushTranscript, analyzed_script: AnalyzedScript, is_sound_listened: bool
) -> str:
    """What the subtitles are computed from: the heard lines, the script's items, the rules, the sound models."""
    finish_rules = get_configuration().finish
    signed_inputs = (
        transcript.segments,
        list_finish_items(analyzed_script),
        finish_rules.alignment,
        finish_rules.placement,
        is_sound_listened,
    )
    return hashlib.sha1(repr(signed_inputs).encode("utf-8")).hexdigest()


def align_transcript_with(
    configuration: Configuration, items: Sequence[FinishScriptItem], segments: Sequence[SubtitleSegment]
) -> tuple[AlignedLine, ...]:
    """The alignment as the app's Python process runs it (`ui/common/background_process.py`): pure Python and long
    (seconds on an hour), so out of the window's process; that process has its own memory, so the configuration is
    given with each task."""
    set_configuration(configuration)
    return align_transcript(items, segments, configuration.finish.alignment)


def analyze_final_episode(
    transcript: RushTranscript,
    analyzed_script: AnalyzedScript,
    scorer: SoundScorer | None,
    previous_subtitles: FinalSubtitles,
    on_progress: Callable[[int, int], None] = lambda _done, _total: None,
    align_lines: LinesAligner = align_transcript_with,
) -> FinalSubtitles:
    """The subtitles of the finished episode, with the user's edits and checks of `previous_subtitles` kept.

    `scorer` None: the sound models are not downloaded; sounds are only heard as lines or guessed. `align_lines`: how
    the alignment is run (the app runs it in its Python process)."""
    segments: tuple[SubtitleSegment, ...] = transcript.segments
    finish_rules = get_configuration().finish
    items = list_finish_items(analyzed_script)
    aligned_lines = align_lines(get_configuration(), items, segments)
    placed_sounds = place_sounds(items, aligned_lines, segments, scorer, finish_rules.placement, on_progress)
    rows = build_subtitle_rows(items, aligned_lines, placed_sounds, segments)
    signature = compute_final_signature(transcript, analyzed_script, scorer is not None)
    return FinalSubtitles(merge_user_edits(previous_subtitles.rows, rows), signature)
