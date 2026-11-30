"""A group of models shown the same way in every Tools dialog: their state, Download / Cancel, the progress."""

from easy_saga.ml.model_files import SOUND_MODELS
from easy_saga.ui.common.model_download_box import (
    BYTES_PER_MEGABYTE,
    ModelDownloadBox,
    describe_download_progress,
    describe_model_state,
)


def test_a_model_state_and_a_download_progress_are_said_one_way():
    assert describe_model_state(True) == "downloaded"
    assert describe_model_state(False) == "not downloaded"
    assert describe_model_state(False, "no network") == "download failed: no network"
    assert describe_download_progress(120 * BYTES_PER_MEGABYTE, 480 * BYTES_PER_MEGABYTE) == "Downloading… 120 / 480 MB"


def test_the_box_lists_its_missing_models_and_follows_the_shared_download(qtbot):
    models_box = ModelDownloadBox(SOUND_MODELS)
    qtbot.addWidget(models_box)
    models_box.show()
    assert models_box.models_label.text().count("not downloaded") == len(SOUND_MODELS)
    assert models_box.download_button.isVisible() and models_box.download_button.text() == "Download models"
    assert not models_box.are_ready()

    shared_download = models_box._model_download
    shared_download.progressed.emit(SOUND_MODELS[0], 2 * BYTES_PER_MEGABYTE, 0)
    assert models_box.status_label.text().startswith("Downloading… 2 / ")
    shared_download.failed.emit(SOUND_MODELS[0], "no network")
    assert models_box.status_label.text() == "Download failed: no network"
    shared_download.failed.emit(SOUND_MODELS[0], "")
    assert models_box.status_label.text() == "Download cancelled."
