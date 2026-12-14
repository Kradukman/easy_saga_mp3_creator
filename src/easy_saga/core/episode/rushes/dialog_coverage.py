"""Which characters a voice of a rush really plays: the share of each character's dialogs it has takes of.

A rush records almost all the dialogs of its character(s). For each voice of a rush (the whole rush before its voices
are found), its main character is the one it has the most dialogs of; a character it cannot be playing is
"excluded", and the linking runs again without that character's dialogs for the voice (`dialog_matching.py`):
- with the casting (the project's actor of each character): a character played by another actor than the main one's
  is excluded; one played by the same actor never is (one actor, two characters);
- otherwise by the counts: under `stray_dialog_coverage` of the character's dialogs (1 of Han's 21 in Luc's rush), or a
  single dialog of a character who has several while the main one has several (Leia's "Et maintenant ?" in Luc's
  rush): a mistake of the linking, not a take.
A clip whose only match is an excluded character keeps that link, hidden, with the automatic kind Outtake (the Kind
cell says why); everything is decided again at each linking.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import CoverageRules
from easy_saga.core.episode.rushes.rush_transcript import (
    NOT_TAKE_KINDS,
    SET_ASIDE_KINDS,
    RushTranscript,
    resolve_clip_link,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

# Under this share of a character's dialogs in a voice of a rush: the character is not recorded there (tuned on the
# example: the characters really recorded cover 43 % or more, the stray ones 17 % or less).


@dataclass(frozen=True)
class DialogCoverage:
    """How many of a character's dialogs a voice of a rush has takes of, of all its dialogs in the script."""

    covered: int
    total: int

    def is_stray(self) -> bool:
        """True when so few of the dialog's words were said that it counts as said only in passing."""
        return self.covered < _get_rules().stray_dialog_coverage * self.total


CoverageKey = tuple[int | None, str]  # (voice, None before the voices are found; character)
ExcludedSpeakers = dict[int | None, frozenset[str]]  # by voice: the characters it cannot be playing


def measure_dialog_coverage(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]
) -> dict[CoverageKey, DialogCoverage]:
    """For each voice of the rush and each character it is linked to: the character's dialogs it covers. Counted:
    the linked clips, the stray ones too, but not those the user set aside (by their kind, or their voice)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    dialog_totals = Counter(dialog_line.speaker for dialog_line in dialog_lines)
    covered_dialogs: dict[CoverageKey, set[int]] = {}
    for clip_marks in transcript.clip_marks:
        is_set_aside_by_user = clip_marks.is_kind_set_by_user and clip_marks.kind in SET_ASIDE_KINDS
        is_not_a_take = clip_marks.kind in NOT_TAKE_KINDS
        if (
            clip_marks.link is None
            or is_set_aside_by_user
            or is_not_a_take
            or clip_marks.voice in transcript.outtake_voices
        ):
            continue
        line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        if line_index is not None:
            coverage_key = (clip_marks.voice, dialogs_by_index[line_index].speaker)
            covered_dialogs.setdefault(coverage_key, set()).add(line_index)
    return {
        coverage_key: DialogCoverage(len(line_indexes), dialog_totals[coverage_key[1]])
        for coverage_key, line_indexes in covered_dialogs.items()
    }


def without_automatic_outtakes(transcript: RushTranscript) -> RushTranscript:
    """The stray clips of the last linking, back to no kind: they are decided again."""
    return replace(
        transcript,
        clip_marks=tuple(
            replace(clip_marks, kind=None)
            if clip_marks.kind in SET_ASIDE_KINDS and not clip_marks.is_kind_set_by_user
            else clip_marks
            for clip_marks in transcript.clip_marks
        ),
    )


def find_excluded_speakers(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], actor_ids_by_speaker: Mapping[str, str]
) -> ExcludedSpeakers:
    """For each voice of the linked rush: the characters it cannot be playing (see the module).

    Args:
        actor_ids_by_speaker: The actor of each character of the script; "" or missing when not cast.
    """
    coverages_by_voice: dict[int | None, dict[str, DialogCoverage]] = {}
    for (voice, speaker), coverage in measure_dialog_coverage(transcript, dialog_lines).items():
        coverages_by_voice.setdefault(voice, {})[speaker] = coverage
    excluded_speakers: ExcludedSpeakers = {}
    for voice, coverages in coverages_by_voice.items():
        main_speaker = _find_main_speaker(coverages)
        voice_actor_id = actor_ids_by_speaker.get(main_speaker, "")
        excluded = set()
        for speaker, coverage in coverages.items():
            if speaker == main_speaker:
                is_excluded = coverage.is_stray()  # even its main character: a cue read by the director
            else:
                actor_id = actor_ids_by_speaker.get(speaker, "")
                is_excluded = _is_excluded(coverage, coverages[main_speaker], actor_id, voice_actor_id)
            if is_excluded:
                excluded.add(speaker)
        if excluded:
            excluded_speakers[voice] = frozenset(excluded)
    return excluded_speakers


VoiceCharacters = dict[int, tuple[str, ...]]  # by voice: the characters it plays, most dialogs first


def find_voice_characters(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...], actor_ids_by_speaker: Mapping[str, str]
) -> VoiceCharacters:
    """For each voice of the linked rush (once its voices are found; not the voices set aside): the characters it
    plays, most dialogs first, without those it cannot be playing (`find_excluded_speakers`). Its improvisations and
    its clips linked to no dialog are said by one of them."""
    excluded_speakers = find_excluded_speakers(transcript, dialog_lines, actor_ids_by_speaker)
    coverages_by_voice: dict[int, list[tuple[str, int]]] = {}
    for (voice, speaker), coverage in measure_dialog_coverage(transcript, dialog_lines).items():
        if voice is not None and speaker not in excluded_speakers.get(voice, frozenset()):
            coverages_by_voice.setdefault(voice, []).append((speaker, coverage.covered))
    return {
        voice: tuple(speaker for speaker, _covered in sorted(speakers, key=lambda pair: -pair[1]))
        for voice, speakers in coverages_by_voice.items()
    }


def find_voice_character(voice_characters: VoiceCharacters, voice: int | None) -> str | None:
    """The one character the voice plays (None: the voice is unknown, or plays several characters)."""
    characters = voice_characters.get(voice, ()) if voice is not None else ()
    return characters[0] if len(characters) == 1 else None


def is_played_by_another_actor(
    coverages: Mapping[CoverageKey, DialogCoverage],
    voice: int | None,
    speaker: str,
    actor_ids_by_speaker: Mapping[str, str],
) -> bool:
    """True when `speaker` and the main character of the voice are cast to two different actors (`coverages` as
    `measure_dialog_coverage` gives them)."""
    voice_coverages = {key[1]: coverage for key, coverage in coverages.items() if key[0] == voice}
    if speaker not in voice_coverages:
        return False
    actor_id = actor_ids_by_speaker.get(speaker, "")
    voice_actor_id = actor_ids_by_speaker.get(_find_main_speaker(voice_coverages), "")
    return bool(actor_id and voice_actor_id and actor_id != voice_actor_id)


def _find_main_speaker(coverages: Mapping[str, DialogCoverage]) -> str:
    """The character a voice plays the most dialogs of."""
    return max(coverages, key=lambda speaker: coverages[speaker].covered)


def _is_excluded(coverage: DialogCoverage, main_coverage: DialogCoverage, actor_id: str, voice_actor_id: str) -> bool:
    """A character not played by the voice: another actor's, else barely covered, else one of its dialogs only."""
    if actor_id and voice_actor_id:
        return actor_id != voice_actor_id
    is_single_dialog_of_several = coverage.covered == 1 and coverage.total >= 2 and main_coverage.covered >= 2
    return coverage.is_stray() or is_single_dialog_of_several


def _get_rules() -> CoverageRules:
    return get_configuration().rushes.coverage
