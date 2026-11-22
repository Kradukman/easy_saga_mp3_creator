"""Tell the improvisations of a rush from the talk around the takes, after the linking (`dialog_matching`).

An actor often plays a dialog as written, then tries other words for it, or adds lines of their own, before the next
dialog: those clips are improvisations of the dialog they follow. What is said before the first take, after a long
pause, by another voice, or with words of the work ("je reprends mon script", "on la refait") is talk, not a take.

For each rush, in recording order, the "current dialog" of a clip is the dialog of the last take before it.
- A bad take that is really a variation becomes an Improvisation of its dialog (its link kept): it has words of its
  own between the dialog's words ("Comment ça se fait ?" for "Comment cela se fait-il ?"), or it says only the end of
  the dialog ("T'es mort !"), and no real take of the same dialog follows it (a stopped take is followed by its retake).
- A clip with no dialog becomes an Improvisation of the current dialog when it is said among its takes: there is a
  current dialog, the pause before it is short, the next take is at most two dialogs of the character further, its
  voice is the voice of the current dialog's take, and it has no words of talk. When the text model is there, the
  meaning decides too: a clip much closer in meaning to the current dialog than to the dialogs around it is an
  improvisation even with a word of talk; one sharing no word with the dialog and no closer to it than to the others
  is talk.
- A clip with no dialog sharing more words with one of the next dialogs than with the current one is a piece of a
  dialog to come ("Vite !" before "Vite, la porte est fermée !"): left without a kind, for the user.
- Every other clip with no dialog is Not a take.
The user's links and kinds are never changed; the automatic kinds are made again at each linking.
"""

import difflib
import statistics
from collections.abc import Callable
from dataclasses import replace

from easy_saga.core.episode.rushes.dialog_matching import normalize_words
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import (
    NOT_TAKE_KINDS,
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    is_outtake,
    resolve_clip_link,
)

# Longest pause before a clip that is still among the takes of a dialog (a longer one: talk, a break).
IMPROV_LARGEST_GAP_SECONDS = 8.0
# The next take after an improvisation is at most this many dialogs of the character further.
IMPROV_LARGEST_SPEAKER_STEP = 2
# Meaning (e5 cosine) closer to the current dialog than the median of the dialogs around, by this much: improvisation.
# Measured on the example: "Comment c'est possible ?" +0.14; "C'est bon pour toi ?" (talk) +0.07.
IMPROV_MEANING_MARGIN = 0.08
# A variation that says only the end: its first word found in the dialog is past the dialog's first words.
_VARIATION_LATE_START_WORDS = 2
_MEANING_NEIGHBOUR_DIALOGS = 10
# A clip sharing more words with one of the next dialogs than with the current one is a piece of it, not improvised.
_NEXT_DIALOGS_LOOKED_AT = 3
_LONG_WORD_LETTERS = 3
# Words of the work said between takes (normalized: no accents, lower case, words split at apostrophes).
_TALK_PHRASES = (
    "script",
    "texte",
    "refais",
    "refait",
    "refaire",
    "recommence",
    "recommencer",
    "reprends",
    "reprend",
    "desole",
    "excuse",
    "excusez",
    "coupez",
    "moteur",
    "ca tourne",
    "c est bon",
    "on y va",
    "encore une",
    "plus fort",
    "moins fort",
    "sorry",
    "again",
    "cut",
    "one more",
    "from the top",
    "let me",
    "ready",
)

TextsEmbedder = Callable[[list[str]], list[list[float]]]  # normalized vectors: cosine = dot product


def detect_improvisations(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    embed_texts: TextsEmbedder | None = None,
) -> tuple[RushTranscript, ...]:
    """The linked transcripts with their automatic Improvisation and Not a take kinds (the user's marks kept).

    Args:
        transcripts: As `link_clips_to_dialogs` returns them.
        dialog_lines: The script's dialogs, in reading order.
        embed_texts: The text model, or None when it is not downloaded (the words and the places decide alone).
    """
    detector = _ImprovisationDetector(dialog_lines, embed_texts)
    return tuple(detector.mark_transcript(transcript) for transcript in transcripts)


def is_variation_of_dialog(clip_text: str, dialog_text: str) -> bool:
    """The clip says the dialog in other words: words of its own between the dialog's, or only the dialog's end."""
    clip_words, dialog_words = normalize_words(clip_text), normalize_words(dialog_text)
    sequence_matcher = difflib.SequenceMatcher(None, clip_words, dialog_words, autojunk=False)
    matching_blocks = [block for block in sequence_matcher.get_matching_blocks() if block.size]
    if not matching_blocks:
        return False
    if matching_blocks[0].b >= _VARIATION_LATE_START_WORDS:
        return True
    first_matched_word = matching_blocks[0].a
    after_last_matched_word = matching_blocks[-1].a + matching_blocks[-1].size
    return any(
        tag in ("replace", "delete") and clip_start >= first_matched_word and clip_end <= after_last_matched_word
        for tag, clip_start, clip_end, _dialog_start, _dialog_end in sequence_matcher.get_opcodes()
    )


def has_talk_words(clip_text: str) -> bool:
    """Words of the work between takes: the script, a retake, an excuse, the director's words."""
    padded_words = f" {' '.join(normalize_words(clip_text))} "
    return any(f" {phrase} " in padded_words for phrase in _TALK_PHRASES)


class _ImprovisationDetector:
    """The script's dialogs, ready to find where each clip of a rush stands."""

    def __init__(self, dialog_lines: tuple[DialogLine, ...], embed_texts: TextsEmbedder | None) -> None:
        self._dialog_lines = dialog_lines
        self._dialog_texts = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
        self._positions_by_line_index = {
            dialog_line.line_index: position for position, dialog_line in enumerate(dialog_lines)
        }
        self._embed_texts = embed_texts

    def mark_transcript(self, transcript: RushTranscript) -> RushTranscript:
        take_positions = self._find_take_positions(transcript)
        marks = list(transcript.clip_marks)
        for row in self._find_improvised_variations(transcript, take_positions):
            marks[row] = replace(marks[row], kind=TakeKind.IMPROVISATION)
        for row, clip_marks in enumerate(transcript.clip_marks):
            if _is_automatic(clip_marks) and clip_marks.link is None and not is_outtake(transcript, row):
                marks[row] = self._mark_unlinked_clip(transcript, row, take_positions)
        return replace(transcript, clip_marks=tuple(marks))

    def _find_take_positions(self, transcript: RushTranscript) -> dict[int, int]:
        """The takes of the rush: row → position of its dialog (outtakes and the user's non-takes left out)."""
        take_positions = {}
        for row, clip_marks in enumerate(transcript.clip_marks):
            if clip_marks.link is None or clip_marks.kind in NOT_TAKE_KINDS or is_outtake(transcript, row):
                continue
            line_index = resolve_clip_link(clip_marks.link, self._dialog_texts)
            if line_index is not None:
                take_positions[row] = self._positions_by_line_index[line_index]
        return take_positions

    def _find_improvised_variations(self, transcript: RushTranscript, take_positions: dict[int, int]) -> list[int]:
        """The automatic bad takes that are variations, with no real take of their dialog after them."""
        variation_rows = [
            row
            for row, position in take_positions.items()
            if transcript.clip_marks[row].kind == TakeKind.BAD
            and _is_automatic(transcript.clip_marks[row])
            and is_variation_of_dialog(transcript.segments[row].text, self._dialog_lines[position].text)
        ]
        real_take_rows = sorted(set(take_positions) - set(variation_rows))
        improvised_rows = []
        for row in variation_rows:
            next_real_take_row = next((take_row for take_row in real_take_rows if take_row > row), None)
            if next_real_take_row is None or take_positions[next_real_take_row] != take_positions[row]:
                improvised_rows.append(row)
        return improvised_rows

    def _mark_unlinked_clip(self, transcript: RushTranscript, row: int, take_positions: dict[int, int]) -> ClipMarks:
        clip_marks = transcript.clip_marks[row]
        previous_take_rows = [take_row for take_row in take_positions if take_row < row]
        if not previous_take_rows:
            return replace(clip_marks, kind=TakeKind.NOT_A_TAKE)  # before the first take
        previous_take_row = previous_take_rows[-1]
        current_position = take_positions[previous_take_row]
        is_among_takes = (
            self._is_pause_short(transcript, row)
            and self._is_next_take_near(row, current_position, take_positions)
            and _is_same_voice(clip_marks.voice, transcript.clip_marks[previous_take_row].voice)
        )
        if self._is_closer_to_a_next_dialog(transcript.segments[row].text, current_position):
            return clip_marks  # a piece of a dialog to come ("Vite !"): the user decides
        if not is_among_takes or not self._sounds_improvised(transcript.segments[row].text, current_position):
            return replace(clip_marks, kind=TakeKind.NOT_A_TAKE)
        current_dialog = self._dialog_lines[current_position]
        return replace(
            clip_marks, link=ClipLink(current_dialog.line_index, current_dialog.text), kind=TakeKind.IMPROVISATION
        )

    def _is_pause_short(self, transcript: RushTranscript, row: int) -> bool:
        """The clip follows the clip before it (outtakes skipped) after a short pause."""
        previous_rows = [previous_row for previous_row in range(row) if not is_outtake(transcript, previous_row)]
        if not previous_rows:
            return False
        pause_seconds = transcript.segments[row].start_seconds - transcript.segments[previous_rows[-1]].end_seconds
        return pause_seconds <= IMPROV_LARGEST_GAP_SECONDS

    def _is_next_take_near(self, row: int, current_position: int, take_positions: dict[int, int]) -> bool:
        """The next take is of the current dialog, or at most two dialogs of its character further (or none)."""
        next_take_rows = [take_row for take_row in take_positions if take_row > row]
        if not next_take_rows:
            return True
        next_position = take_positions[next_take_rows[0]]
        if next_position < current_position:
            return False
        speaker = self._dialog_lines[current_position].speaker
        speaker_steps = sum(
            1
            for position in range(current_position + 1, next_position + 1)
            if self._dialog_lines[position].speaker == speaker
        )
        return speaker_steps <= IMPROV_LARGEST_SPEAKER_STEP

    def _is_closer_to_a_next_dialog(self, clip_text: str, current_position: int) -> bool:
        """The clip shares more real words with one of the next dialogs than with the current one."""
        current_shared_count = _count_shared_long_words(clip_text, self._dialog_lines[current_position].text)
        last_position = min(len(self._dialog_lines), current_position + _NEXT_DIALOGS_LOOKED_AT + 1)
        return any(
            _count_shared_long_words(clip_text, self._dialog_lines[position].text) > current_shared_count
            for position in range(current_position + 1, last_position)
        )

    def _sounds_improvised(self, clip_text: str, current_position: int) -> bool:
        """No words of talk (unless the meaning is close to the dialog), and not further in meaning than the others."""
        meaning_margin = self._measure_meaning_margin(clip_text, current_position)
        if has_talk_words(clip_text):
            return meaning_margin is not None and meaning_margin >= IMPROV_MEANING_MARGIN
        if meaning_margin is not None and meaning_margin < 0:
            return _shares_words(clip_text, self._dialog_lines[current_position].text)
        return True

    def _measure_meaning_margin(self, clip_text: str, current_position: int) -> float | None:
        """How much closer in meaning the clip is to the current dialog than to the dialogs around (None: no model)."""
        if self._embed_texts is None:
            return None
        first_position = max(0, current_position - _MEANING_NEIGHBOUR_DIALOGS)
        last_position = min(len(self._dialog_lines), current_position + _MEANING_NEIGHBOUR_DIALOGS + 1)
        neighbour_positions = [
            position for position in range(first_position, last_position) if position != current_position
        ]
        if not neighbour_positions:
            return None
        compared_texts = [self._dialog_lines[position].text for position in [current_position, *neighbour_positions]]
        clip_vector, *dialog_vectors = self._embed_texts([clip_text, *compared_texts])
        similarities = [_dot(clip_vector, dialog_vector) for dialog_vector in dialog_vectors]
        return similarities[0] - statistics.median(similarities[1:])


def _is_automatic(clip_marks: ClipMarks) -> bool:
    return not (clip_marks.is_link_set_by_user or clip_marks.is_kind_set_by_user)


def _is_same_voice(clip_voice: int | None, take_voice: int | None) -> bool:
    return clip_voice is None or take_voice is None or clip_voice == take_voice


def _count_shared_long_words(clip_text: str, dialog_text: str) -> int:
    """Words in common that carry meaning (3 letters or more: not "tu", "de", "a")."""
    shared_words = set(normalize_words(clip_text)) & set(normalize_words(dialog_text))
    return sum(1 for word in shared_words if len(word) >= _LONG_WORD_LETTERS)


def _shares_words(clip_text: str, dialog_text: str) -> bool:
    return bool(set(normalize_words(clip_text)) & set(normalize_words(dialog_text)))


def _dot(first_vector: list[float], second_vector: list[float]) -> float:
    return sum(first_value * second_value for first_value, second_value in zip(first_vector, second_vector))
