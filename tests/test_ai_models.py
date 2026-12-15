"""The AI models' settings of this computer: the chosen models, the cores, the speeds measured."""

import numpy
from PySide6.QtCore import QSettings

from easy_saga.ml.model_files import LIGHT_SPEECH
from easy_saga.ui.common.ai_models import (
    MODEL_SPEED_SETTING,
    MeasuredSpeed,
    get_model_speed,
    record_model_speed,
)


def test_a_speed_measured_with_numpy_floats_is_read_back(qapp):
    record_model_speed(LIGHT_SPEECH.key, MeasuredSpeed(numpy.float64(600.5), numpy.float64(40.0)))
    assert get_model_speed(LIGHT_SPEECH.key) == MeasuredSpeed(600.5, 40.0)


def test_an_unreadable_saved_speed_is_forgotten_instead_of_crashing(qapp):
    setting_key = MODEL_SPEED_SETTING.format(LIGHT_SPEECH.key)
    QSettings().setValue(setting_key, [numpy.float64(600.0), numpy.float64(40.0)])  # what an older version saved

    # macOS cannot read these Python objects back: the value is forgotten; Linux and Windows read them as numbers
    read_speed = get_model_speed(LIGHT_SPEECH.key)
    assert read_speed in (None, MeasuredSpeed(600.0, 40.0))
    if read_speed is None:
        assert not QSettings().contains(setting_key)
