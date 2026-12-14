"""The sound library written as a Reaper Media Explorer database, with the tags."""

from pathlib import Path

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound, SoundAnalysis
from easy_saga.core.application.sound_library.reaper_file_list import build_reaper_file_list, write_reaper_file_list

ANALYSIS = SoundAnalysis(("ced", "clap"), {}, {}, (), 65.4321)
# The paths as this system writes them (Reaper gets the system's own: "\\Sons\\horse.wav" on Windows).
SOUNDS_FOLDER = str(Path("/Sons"))
HORSE_PATH = str(Path("/Sons/horse.wav"))
RAIN_PATH = str(Path('/Sons/Water/rain "heavy".wav'))


def _library():
    horse = LibrarySound(Path("/Sons/horse.wav"), 14936, 905863770, ANALYSIS)
    rain = LibrarySound(Path('/Sons/Water/rain "heavy".wav'), 5_000_000_000, 1)
    return LibraryFolder(Path("/Sons"), [horse], [LibraryFolder(Path("/Sons/Water"), [rain])])


def test_every_sound_is_listed_with_its_tags():
    file_list = build_reaper_file_list(
        [_library()], {Path("/Sons/horse.wav"): ["Horse", "Clip-clop", "hooves", "Animal"]}
    )
    assert file_list.splitlines() == [
        f'PATH "{SOUNDS_FOLDER}"',
        f'FILE "{HORSE_PATH}" 14936 0 905863770 0',
        'DATA "d:Horse; Clip-clop; hooves" "g:SFX" "u:Horse; Clip-clop; hooves; Animal" "l:1:05.432"',
        f"FILE '{RAIN_PATH}' 705032704 1 1 0",  # Reaper has no escape: other quotes
    ]


def test_the_file_is_written(tmp_path):
    file_list_path = tmp_path / "MediaDB" / "EasySaga.ReaperFileList"
    write_reaper_file_list(file_list_path, [_library()], {})
    assert file_list_path.read_text(encoding="utf-8").startswith(f'PATH "{SOUNDS_FOLDER}"\nFILE')
