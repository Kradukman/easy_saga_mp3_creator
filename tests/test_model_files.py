"""Tests for the model downloads (local file URLs, no network)."""

import hashlib

import pytest

from easy_saga.ml.model_files import (
    DownloadCancelledError,
    ModelFile,
    ModelSpec,
    download_model,
    is_model_downloaded,
)

MODEL_CONTENT = b"fake model weights" * 1000


def _build_model_spec(tmp_path, checksum: str | None = None) -> ModelSpec:
    source_path = tmp_path / "source" / "model.onnx"
    source_path.parent.mkdir()
    source_path.write_bytes(MODEL_CONTENT)
    expected_checksum = checksum or hashlib.sha256(MODEL_CONTENT).hexdigest()
    return ModelSpec(
        "fake-model", (ModelFile("model.onnx", source_path.as_uri(), expected_checksum, len(MODEL_CONTENT)),)
    )


def test_download_checks_and_renames_the_file(tmp_path):
    model_spec = _build_model_spec(tmp_path)
    models_folder = tmp_path / "models"
    progress_reports = []
    assert not is_model_downloaded(model_spec, models_folder)
    download_model(model_spec, models_folder, lambda done, total: progress_reports.append((done, total)), lambda: False)
    assert is_model_downloaded(model_spec, models_folder)
    assert (models_folder / "fake-model" / "model.onnx").read_bytes() == MODEL_CONTENT
    assert progress_reports[-1] == (len(MODEL_CONTENT), len(MODEL_CONTENT))


def test_wrong_checksum_removes_the_partial_file(tmp_path):
    model_spec = _build_model_spec(tmp_path, checksum="0" * 64)
    models_folder = tmp_path / "models"
    with pytest.raises(ValueError):
        download_model(model_spec, models_folder, lambda done, total: None, lambda: False)
    assert list((models_folder / "fake-model").iterdir()) == []


def test_cancel_stops_and_cleans_up(tmp_path):
    model_spec = _build_model_spec(tmp_path)
    models_folder = tmp_path / "models"
    with pytest.raises(DownloadCancelledError):
        download_model(model_spec, models_folder, lambda done, total: None, lambda: True)
    assert not is_model_downloaded(model_spec, models_folder)
    assert list((models_folder / "fake-model").iterdir()) == []
