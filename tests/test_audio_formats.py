"""Which files can be dropped as a rush."""

import pytest

from easy_saga.audio.audio_formats import has_supported_audio_extension, is_supported_audio_file


@pytest.mark.parametrize("file_name", ["take.wav", "take.aiff", "take.aif", "take.mp3", "take.flac", "take.ogg"])
def test_every_listed_format_is_supported(tmp_path, file_name):
    audio_path = tmp_path / file_name
    audio_path.write_bytes(b"")
    assert is_supported_audio_file(audio_path)


def test_upper_case_extension_is_supported(tmp_path):
    audio_path = tmp_path / "TAKE.WAV"
    audio_path.write_bytes(b"")
    assert is_supported_audio_file(audio_path)


def test_other_format_and_folder_are_refused(tmp_path):
    text_path = tmp_path / "notes.txt"
    text_path.write_text("hello", encoding="utf-8")
    folder_path = tmp_path / "folder.wav"
    folder_path.mkdir()
    assert not is_supported_audio_file(text_path)
    assert not is_supported_audio_file(folder_path)
    assert not is_supported_audio_file(tmp_path / "missing.wav")


def test_extension_check_reads_no_disk(tmp_path):
    assert has_supported_audio_extension(tmp_path / "missing.FLAC")
    assert not has_supported_audio_extension(tmp_path / "notes.txt")
    assert not has_supported_audio_extension(tmp_path / "wav")
