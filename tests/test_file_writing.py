"""Files written whole or not at all, and JSON files read with a fallback."""

import pytest

from easy_saga.core.common.file_writing import (
    TEMPORARY_SUFFIX,
    read_json_or_none,
    write_file_atomically,
    write_json_atomically,
    write_text_atomically,
)


def test_a_text_file_is_written_in_a_new_folder_with_no_temporary_file_left(tmp_path):
    file_path = tmp_path / "new folder" / "notes.srt"

    write_text_atomically(file_path, "Cœur")

    assert file_path.read_text(encoding="utf-8") == "Cœur"
    assert list(file_path.parent.iterdir()) == [file_path]


def test_a_failed_write_keeps_the_old_file_whole(tmp_path):
    file_path = tmp_path / "project.json"
    file_path.write_text("old", encoding="utf-8")

    def write_half(temporary_file):
        temporary_file.write(b"ha")
        raise OSError("disk full")

    with pytest.raises(OSError):
        write_file_atomically(file_path, write_half)

    assert file_path.read_text(encoding="utf-8") == "old"
    assert not file_path.with_name(file_path.name + TEMPORARY_SUFFIX).exists()


def test_a_json_file_reads_back_as_written(tmp_path):
    file_path = tmp_path / "index.json"

    write_json_atomically(file_path, {"name": "Élise", "count": 2}, indent=1)

    assert read_json_or_none(file_path, "test file") == {"name": "Élise", "count": 2}


def test_a_missing_or_broken_json_file_reads_as_none(tmp_path):
    broken_path = tmp_path / "broken.json"
    broken_path.write_text("{not json", encoding="utf-8")

    assert read_json_or_none(tmp_path / "missing.json", "test file") is None
    assert read_json_or_none(broken_path, "test file") is None
