"""The clips of a rush grouped by voice, from synthetic voice signatures."""

import numpy

from easy_saga.core.episode.rushes.voice_grouping import group_voices

_RANDOM = numpy.random.default_rng(7)


def _voice_signatures(voice_directions, clip_voices, spread=0.15):
    """Clips around their voice's direction (a little noise each), normalised like the real ones."""
    rows = [
        voice_directions[voice] + spread * _RANDOM.standard_normal(len(voice_directions[voice]))
        for voice in clip_voices
    ]
    signatures = numpy.array(rows)
    return signatures / numpy.linalg.norm(signatures, axis=1, keepdims=True)


def _directions(count, size=32):
    return [numpy.eye(size)[index] for index in range(count)]  # orthogonal: well apart


def test_two_voices_are_found_and_numbered_by_size():
    clip_voices = [0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 0, 1]  # voice "1" says the most
    signatures = _voice_signatures(_directions(2), clip_voices)

    voices = group_voices(signatures, [2.0] * len(clip_voices))

    assert voices == tuple(1 if clip_voice == 1 else 2 for clip_voice in clip_voices)


def test_one_voice_stays_one_voice():
    signatures = _voice_signatures(_directions(1), [0] * 10)
    assert group_voices(signatures, [2.0] * 10) == (1,) * 10
    assert group_voices(numpy.zeros((0, 0)), []) == ()


def test_short_clips_and_tiny_groups_join_the_nearest_voice():
    clip_voices = [0] * 9 + [1] * 9 + [2, 2]  # voice 2: two clips (a cough), not a voice, though 10 % of the clips
    durations = [2.0] * 20
    durations[3] = 0.3  # too short to form a group, still given a voice
    signatures = _voice_signatures(_directions(3), clip_voices)

    voices = group_voices(signatures, durations)

    assert set(voices) == {1, 2}
    assert voices[3] == voices[0]


def test_a_voice_with_too_few_clips_joins_the_nearest_one():
    clip_voices = [0] * 30 + [1] * 15 + [2] * 3  # voice 2: 3 clips of 48, under a tenth
    signatures = _voice_signatures(_directions(3), clip_voices)

    voices = group_voices(signatures, [2.0] * len(clip_voices))

    assert set(voices) == {1, 2}
