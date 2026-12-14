"""Files written whole or not at all, and JSON files read with a fallback."""

from datetime import datetime

import pytest

from easy_saga.core.common.file_writing import (
    make_safe_file_stem,
    with_extension,
    TEMPORARY_SUFFIX,
    find_free_path,
    format_file_date,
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


def test_bytes_that_are_not_utf8_are_written_back_as_they_were(tmp_path):
    file_path = tmp_path / "reaper.ini"
    original_bytes = b"[other]\r\nname=caf\xe9\r\n"
    file_path.write_bytes(original_bytes)
    read_text = file_path.read_bytes().decode("utf-8", errors="surrogateescape")

    write_text_atomically(file_path, read_text, errors="surrogateescape")

    assert file_path.read_bytes() == original_bytes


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


def test_a_free_path_is_the_wished_one_or_the_first_number_not_taken(tmp_path):
    wished_path = tmp_path / "Episode 1.rpp"
    assert find_free_path(wished_path) == wished_path

    wished_path.write_text("", encoding="utf-8")
    (tmp_path / "Episode 1 2.rpp").write_text("", encoding="utf-8")

    assert find_free_path(wished_path) == tmp_path / "Episode 1 3.rpp"
    assert find_free_path(wished_path, "_v{0}") == tmp_path / "Episode 1_v2.rpp"


def test_a_file_date_sorts_in_time_order():
    earlier = format_file_date(datetime(2026, 12, 3, 9, 5, 7))
    later = format_file_date(datetime(2026, 12, 3, 10, 0, 0, 1))

    assert earlier == "20261203-090507-000000" and earlier < later


@pytest.mark.parametrize(
    ("text", "safe_stem"),
    [
        ("Acte 1 : Départ ?", "Acte 1 - Départ -"),
        ('Le "grand" <soir>|fin*', "Le -grand- -soir--fin-"),
        ("Joe / Jack\\Bob", "Joe - Jack-Bob"),
        ("Fin...  ", "Fin"),
        ("con", "_con"),
        ("COM3", "_COM3"),
        ("Épisode 1.5", "Épisode 1.5"),
        ("???", "---"),
        ("", ""),
    ],
)
def test_a_file_stem_is_valid_on_every_system(text, safe_stem):
    assert make_safe_file_stem(text) == safe_stem


@pytest.mark.parametrize(
    ("chosen_name", "kept_name"),
    [("Ep 1.5", "Ep 1.5.rpp"), ("Ep 1", "Ep 1.rpp"), ("Ep 1.rpp", "Ep 1.rpp"), ("Ep 1.RPP", "Ep 1.RPP")],
)
def test_an_extension_is_added_without_cutting_a_dotted_name(tmp_path, chosen_name, kept_name):
    assert with_extension(tmp_path / chosen_name, ".rpp") == tmp_path / kept_name
