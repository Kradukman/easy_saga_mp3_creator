"""Saturations (clipping): 3+ samples in a row at full scale on one channel, nearby runs merged."""

import numpy
import pytest

from easy_saga.audio.saturation_detection import Saturation, SaturationDetector, find_next_saturation

SAMPLE_RATE = 1000  # one sample per millisecond: easy times


def _detect(*blocks):
    detector = SaturationDetector(SAMPLE_RATE)
    for block in blocks:
        detector.add_block(block if block.ndim == 2 else block[:, None])
    detector.finish()
    return detector


def _signal(frame_count=1000, level=0.5):
    return numpy.full(frame_count, level, dtype="float32")


def test_a_run_of_saturated_samples_is_one_saturation_at_its_time():
    samples = _signal()
    samples[100:105] = 1.0

    saturations = _detect(samples).get_saturations()

    assert len(saturations) == 1
    assert saturations[0].start_seconds == pytest.approx(0.100)
    assert saturations[0].end_seconds == pytest.approx(0.105)


def test_a_single_or_double_sample_at_full_scale_is_a_peak_not_a_saturation():
    samples = _signal()
    samples[100] = 1.0
    samples[300:302] = -1.0
    assert _detect(samples).get_saturations() == ()


def test_negative_full_scale_and_float_values_past_one_count():
    samples = _signal()
    samples[200:204] = -1.0
    samples[600:603] = 1.4
    assert len(_detect(samples).get_saturations()) == 2


def test_a_run_split_across_two_blocks_is_found_once():
    first_block = _signal(500)
    second_block = _signal(500)
    first_block[-2:] = 1.0
    second_block[:2] = 1.0

    detector = _detect(first_block, second_block)

    assert detector.get_saturated_runs() == [(498, 502)]


def test_a_run_reaching_the_end_of_the_file_is_kept():
    samples = _signal()
    samples[-4:] = 1.0
    assert _detect(samples).get_saturated_runs() == [(996, 1000)]


def test_clipping_on_one_channel_of_a_stereo_file_is_found():
    stereo_samples = numpy.stack([_signal(), _signal()], axis=1)
    stereo_samples[400:410, 1] = 1.0  # right channel only; the mono mix would stay at 0.75
    assert len(_detect(stereo_samples).get_saturations()) == 1


def test_runs_close_together_are_merged_and_far_ones_are_not():
    samples = _signal(2000)
    samples[100:105] = 1.0
    samples[115:120] = 1.0  # 10 ms later: the same shout
    samples[400:405] = 1.0  # 280 ms later: another one

    saturations = _detect(samples).get_saturations()

    assert len(saturations) == 2
    assert saturations[0].start_seconds == pytest.approx(0.100)
    assert saturations[0].end_seconds == pytest.approx(0.120)


def test_a_clean_loud_signal_has_no_saturation():
    clean_sine = (0.9 * numpy.sin(numpy.linspace(0, 200, 5000))).astype("float32")
    assert _detect(clean_sine).get_saturations() == ()


SATURATIONS = (Saturation(0.5, 0.6), Saturation(1.25, 1.3), Saturation(3.0, 3.1))


def test_next_saturation_after_a_position_wraps_to_the_first():
    assert find_next_saturation(SATURATIONS, 0.0) == SATURATIONS[0]
    assert find_next_saturation(SATURATIONS, 0.8) == SATURATIONS[1]
    assert find_next_saturation(SATURATIONS, 1.25) == SATURATIONS[2]  # at the start of one: the following one
    assert find_next_saturation(SATURATIONS, 3.0) == SATURATIONS[0]  # after the last: back to the first
    assert find_next_saturation((), 1.0) is None
