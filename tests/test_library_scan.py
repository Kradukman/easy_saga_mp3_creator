"""Scan of a sound library folder: audio files by extension, subfolders holding sounds, sorted, hidden skipped."""

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound, scan_library_folder


def _write_files(root, *relative_paths):
    for relative_path in relative_paths:
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"1234")


def _names(sounds):
    return [sound.path.name for sound in sounds]


def test_scan_lists_audio_files_of_every_subfolder(tmp_path):
    _write_files(tmp_path, "door.wav", "Impacts/metal_hit.WAV", "Impacts/Metal/clang.flac", "Ambiances/rain.mp3")
    scanned_folder = scan_library_folder(tmp_path)
    assert _names(scanned_folder.audio_files) == ["door.wav"]
    assert [subfolder.path.name for subfolder in scanned_folder.subfolders] == ["Ambiances", "Impacts"]
    impacts_folder = scanned_folder.subfolders[1]
    assert _names(impacts_folder.audio_files) == ["metal_hit.WAV"]
    assert _names(impacts_folder.subfolders[0].audio_files) == ["clang.flac"]
    assert scanned_folder.count_audio_files() == 4
    assert scanned_folder.count_folders() == 4


def test_scan_skips_other_files_hidden_entries_and_folders_without_sounds(tmp_path):
    _write_files(tmp_path, "notes.txt", ".hidden.wav", ".cache/kept_out.wav", "Empty/readme.md", "Sounds/a.ogg")
    (tmp_path / "Nothing").mkdir()
    scanned_folder = scan_library_folder(tmp_path)
    assert scanned_folder.audio_files == []
    assert [subfolder.path.name for subfolder in scanned_folder.subfolders] == ["Sounds"]


def test_scan_sorts_ignoring_case_and_keeps_sizes(tmp_path):
    _write_files(tmp_path, "b.wav", "A.wav", "c.aiff")
    scanned_folder = scan_library_folder(tmp_path)
    assert _names(scanned_folder.audio_files) == ["A.wav", "b.wav", "c.aiff"]
    first_sound = scanned_folder.audio_files[0]
    assert (first_sound.path, first_sound.size_bytes) == (tmp_path / "A.wav", 4)
    assert first_sound.modified_seconds == int((tmp_path / "A.wav").stat().st_mtime)
    assert first_sound.analysis is None
    assert first_sound.is_same_file_as(LibrarySound(tmp_path / "A.wav", 4, first_sound.modified_seconds))
    assert not first_sound.is_same_file_as(LibrarySound(tmp_path / "A.wav", 5, first_sound.modified_seconds))


def test_scan_does_not_follow_a_link_to_a_folder(tmp_path):
    _write_files(tmp_path, "Sounds/a.wav")
    (tmp_path / "Sounds" / "loop").symlink_to(tmp_path, target_is_directory=True)
    scanned_folder = scan_library_folder(tmp_path)
    assert scanned_folder.count_audio_files() == 1


def test_scan_of_a_missing_folder_is_empty(tmp_path):
    assert scan_library_folder(tmp_path / "gone") == LibraryFolder(tmp_path / "gone")


def test_all_audio_files_are_listed_in_tree_order(tmp_path):
    _write_files(tmp_path, "z.wav", "Sub/a.wav", "Sub/Deeper/b.wav")
    assert _names(scan_library_folder(tmp_path).list_all_audio_files()) == ["z.wav", "a.wav", "b.wav"]
