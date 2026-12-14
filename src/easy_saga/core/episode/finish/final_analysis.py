"""The finished episode's subtitles computed from its transcript and the script, in one call (run in the background).

The steps: the script's items (`finish_script_items`) → the heard lines linked to the dialogs (`transcript_alignment`)
→ the sounds placed (`non_spoken_placement`) → the rows (`final_subtitles`), the user's earlier edits and checks kept.
Its signature says what it was computed from: an episode opened again with the same audio, script, rules and
sound models is not analysed again.
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from functools import partial

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.active import get_configuration, set_configuration
from easy_saga.core.common.configuration.sections import Configuration, FinishConfiguration
from easy_saga.core.common.model_protocols import TextEmbeddingModel
from easy_saga.core.episode.finish.character_voices import (
    build_character_voices,
    build_voice_part_chooser,
    find_line_speakers,
    pick_speaker,
)
from easy_saga.core.episode.finish.dialog_exchanges import PartChooser
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, build_subtitle_rows, merge_user_edits
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, list_finish_items
from easy_saga.core.episode.finish.gap_filling import LineVoice
from easy_saga.core.episode.finish.heard_voices import HeardVoices
from easy_saga.core.episode.finish.non_spoken_placement import SoundScorer, place_sounds
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, align_transcript
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.classified_script import AnalyzedScript

# (configuration, items, heard lines, voices or None, casting, text model maker or None) → the aligned lines
# (`align_transcript_with`).
LinesAligner = Callable[..., tuple[AlignedLine, ...]]
# Builds the text model where the alignment runs (the app's Python process: `core/` never imports the models).
TextEmbedderMaker = Callable[[], TextEmbeddingModel]


def compute_final_signature(
    transcript: RushTranscript,
    analyzed_script: AnalyzedScript,
    is_sound_listened: bool,
    voices_model_key: str = "",
    is_meaning_used: bool = False,
) -> str:
    """What the subtitles are computed from: the heard lines, the script's items, the rules, the sound models, the
    voices' model ("" without voices), the text model and Rushes' improvisation rules (the variations)."""
    finish_rules = get_configuration().finish
    meaning_rules = get_configuration().rushes.improvisation if is_meaning_used else None
    signed_inputs = (
        transcript.segments,
        list_finish_items(analyzed_script),
        finish_rules.alignment,
        finish_rules.placement,
        is_sound_listened,
        finish_rules.voices,
        voices_model_key,
        meaning_rules,
    )
    return hashlib.sha1(repr(signed_inputs).encode("utf-8")).hexdigest()


def align_transcript_with(
    configuration: Configuration,
    items: Sequence[FinishScriptItem],
    segments: Sequence[SubtitleSegment],
    heard_voices: HeardVoices | None = None,
    actor_ids_by_speaker: Mapping[str, str] | None = None,
    make_text_embedder: TextEmbedderMaker | None = None,
) -> tuple[AlignedLine, ...]:
    """The alignment as the app's Python process runs it (`ui/common/background_process.py`): pure Python and long
    (seconds on an hour), so out of the window's process; that process has its own memory, so the configuration is
    given with each task. With the lines' voices, they choose the parts of exchanges (`build_voice_part_chooser`); with
    the text model (built here, once), the variations are found."""
    set_configuration(configuration)
    make_part_chooser = make_line_voice = None
    if heard_voices is not None:
        voice_arguments = (items, segments, heard_voices, actor_ids_by_speaker or {}, configuration.finish)
        make_part_chooser = partial(_make_voice_part_chooser, *voice_arguments)
        make_line_voice = partial(_make_line_voice, *voice_arguments)
    embed_texts = make_text_embedder().embed if make_text_embedder is not None else None
    return align_transcript(
        items, segments, configuration.finish.alignment, make_part_chooser, make_line_voice, embed_texts
    )


def analyze_final_episode(
    transcript: RushTranscript,
    analyzed_script: AnalyzedScript,
    scorer: SoundScorer | None,
    previous_subtitles: FinalSubtitles,
    on_progress: Callable[[int, int], None] = lambda _done, _total: None,
    align_lines: LinesAligner = align_transcript_with,
    heard_voices: HeardVoices | None = None,
    actor_ids_by_speaker: Mapping[str, str] | None = None,
    make_text_embedder: TextEmbedderMaker | None = None,
) -> FinalSubtitles:
    """The subtitles of the finished episode, with the user's edits and checks of `previous_subtitles` kept.

    `scorer` None: the sound models are not downloaded; sounds are only heard as lines or guessed. `align_lines`: how
    the alignment is run (the app runs it in its Python process). `heard_voices` (when they are of these lines): who
    speaks the parts of exchanges, the lines not in the script and the cries heard as lines; `actor_ids_by_speaker`:
    the casting (one actor's characters are never told apart by the voice). `make_text_embedder` (the text model is
    downloaded): the dialogs said in other words are found (variations)."""
    segments: tuple[SubtitleSegment, ...] = transcript.segments
    finish_rules = get_configuration().finish
    items = list_finish_items(analyzed_script)
    if heard_voices is not None and not heard_voices.is_for(segments, heard_voices.model_key):
        heard_voices = None
    casting = actor_ids_by_speaker or {}
    aligned_lines = align_lines(get_configuration(), items, segments, heard_voices, casting, make_text_embedder)
    line_speakers: dict[int, str] = {}
    if heard_voices is not None:
        character_voices = build_character_voices(aligned_lines, items, segments, heard_voices, finish_rules.voices)
        line_speakers = find_line_speakers(aligned_lines, heard_voices, character_voices, casting, finish_rules.voices)
    placed_sounds = place_sounds(
        items, aligned_lines, segments, scorer, finish_rules.placement, on_progress, line_speakers
    )
    rows = build_subtitle_rows(items, aligned_lines, placed_sounds, segments, line_speakers)
    voices_model_key = heard_voices.model_key if heard_voices is not None else ""
    is_meaning_used = make_text_embedder is not None
    signature = compute_final_signature(
        transcript, analyzed_script, scorer is not None, voices_model_key, is_meaning_used
    )
    return FinalSubtitles(merge_user_edits(previous_subtitles.rows, rows), signature)


def _make_voice_part_chooser(
    items: Sequence[FinishScriptItem],
    segments: Sequence[SubtitleSegment],
    heard_voices: HeardVoices,
    actor_ids_by_speaker: Mapping[str, str],
    finish_rules: FinishConfiguration,
    lines_before_exchanges: tuple[AlignedLine, ...],
    dialogs: list[FinishScriptItem],
) -> PartChooser:
    """The voices' chooser, with each character's voice learnt from the lines linked before the exchanges."""
    character_voices = build_character_voices(
        lines_before_exchanges, items, segments, heard_voices, finish_rules.voices
    )
    return build_voice_part_chooser(
        heard_voices.signatures,
        [dialog.speaker for dialog in dialogs],
        character_voices,
        actor_ids_by_speaker,
        finish_rules.voices,
        finish_rules.alignment,
    )


def _make_line_voice(
    items: Sequence[FinishScriptItem],
    segments: Sequence[SubtitleSegment],
    heard_voices: HeardVoices,
    actor_ids_by_speaker: Mapping[str, str],
    finish_rules: FinishConfiguration,
    lines_so_far: tuple[AlignedLine, ...],
    _dialogs: list[FinishScriptItem],
) -> LineVoice:
    """Each heard line's character from its voice (each character's voice learnt from the lines linked so far)."""
    character_voices = build_character_voices(lines_so_far, items, segments, heard_voices, finish_rules.voices)
    characters = list(character_voices)

    def find_line_voice(segment_index: int) -> str | None:
        signature = heard_voices.signatures[segment_index]
        return pick_speaker(signature, characters, character_voices, actor_ids_by_speaker, finish_rules.voices)

    return find_line_voice
