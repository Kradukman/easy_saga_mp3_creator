"""The Reaper project writer: folder depths, items (with their fades), muted tracks, source types, quoting.

The plans are built by hand: `_plan()` has an empty track and an empty folder, which `build_montage_plan` no longer
makes, to check that the writer still closes every folder."""

import re

from easy_saga.core.episode.montage.montage_plan import MontageClip, MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_project import save_reaper_project, write_reaper_project


def _clip(rush_path="/rushes/day1.wav", gain_db=0.0, name="Hello all."):
    return MontageClip(rush_path, 12.5, 2.25, 3.0, gain_db, name)


def _plan():
    good_takes = MontageFolder(
        "Good take", tracks=(MontageTrack("Good take 1", (_clip(),)), MontageTrack("Good take 2", ()))
    )
    bad_takes = MontageFolder("Bad take", tracks=(MontageTrack("Bad take 1", (_clip(),)),))
    joe = MontageFolder("Joe", (MontageFolder("VO", (good_takes, bad_takes)),))
    neli = MontageFolder("Neli")  # no clip at all
    return MontagePlan((joe, neli))


def _track_names_and_isbus(project_text):
    return re.findall(r"NAME \"([^\"]*)\"\n\s*ISBUS (-?\d+ -?\d+)", project_text)


def test_folders_open_and_their_last_track_closes_them():
    assert _track_names_and_isbus(write_reaper_project(_plan())) == [
        ("Joe", "1 1"),
        ("VO", "1 1"),
        ("Good take", "1 1"),
        ("Good take 1", "0 0"),
        ("Good take 2", "2 -1"),
        ("Bad take", "1 1"),
        ("Bad take 1", "2 -3"),  # closes Bad take, VO and Joe
        ("Neli", "0 0"),  # an empty folder is a plain track
    ]


def test_an_item_has_its_place_length_offset_volume_name_and_file():
    plan = MontagePlan((MontageFolder("Joe", tracks=(MontageTrack("Good take 1", (_clip(gain_db=-6.0),)),)),))

    project_text = write_reaper_project(plan)

    assert "POSITION 3\n" in project_text
    assert "LENGTH 2.25\n" in project_text
    assert "SOFFS 12.5\n" in project_text
    assert "VOLPAN 0.501187 0 1 -1\n" in project_text
    assert '<SOURCE WAVE\n        FILE "/rushes/day1.wav"' in project_text
    assert project_text.startswith("<REAPER_PROJECT") and project_text.endswith(">\n")
    stripped_lines = [line.strip() for line in project_text.splitlines()]
    opened_chunk_count = sum(line.startswith("<") for line in stripped_lines)
    assert opened_chunk_count == stripped_lines.count(">")  # every chunk is closed


def test_the_source_type_follows_the_file_extension():
    for rush_path, source_type in (("a.MP3", "MP3"), ("a.flac", "FLAC"), ("a.ogg", "VORBIS"), ("a.aif", "WAVE")):
        plan = MontagePlan((MontageFolder("Joe", tracks=(MontageTrack("t", (_clip(rush_path),)),)),))
        assert f"<SOURCE {source_type}\n" in write_reaper_project(plan)


def test_a_name_with_double_quotes_is_written_between_single_quotes():
    plan = MontagePlan((MontageFolder("Joe", tracks=(MontageTrack("t", (_clip(name='He said "go"'),)),)),))
    assert "NAME 'He said \"go\"'" in write_reaper_project(plan)


def test_the_project_is_saved_as_a_text_file(tmp_path):
    project_path = tmp_path / "Episode 1.rpp"
    save_reaper_project(_plan(), project_path)
    assert project_path.read_text(encoding="utf-8") == write_reaper_project(_plan())


def test_every_item_fades_in_and_out():
    plan = MontagePlan((MontageFolder("Joe", tracks=(MontageTrack("Good take 1", (_clip(),)),)),))
    project_text = write_reaper_project(plan)
    assert "FADEIN 1 0.25 0 1 0 0 0\n" in project_text
    assert "FADEOUT 1 0.25 0 1 0 0 0\n" in project_text


def test_only_the_muted_tracks_are_written_muted():
    tracks = (MontageTrack("Good take 1", (_clip(),)), MontageTrack("Good take 2", (_clip(),), is_muted=True))
    project_text = write_reaper_project(MontagePlan((MontageFolder("Joe", tracks=tracks),)))
    assert project_text.count("MUTESOLO 1 0 0") == 1
    assert re.search(r'NAME "Good take 2"\n\s*ISBUS 2 -1\n\s*MUTESOLO 1 0 0', project_text)


def test_the_fades_last_the_plans_time_and_at_most_half_of_the_clip():
    def fade_lines(fade_seconds, clip):
        plan = MontagePlan((MontageFolder("Joe", tracks=(MontageTrack("t", (clip,)),)),), fade_seconds)
        return [line.strip() for line in write_reaper_project(plan).splitlines() if line.strip().startswith("FADE")]

    assert fade_lines(0.5, _clip()) == ["FADEIN 1 0.5 0 1 0 0 0", "FADEOUT 1 0.5 0 1 0 0 0"]
    assert fade_lines(0.0, _clip()) == ["FADEIN 1 0 0 1 0 0 0", "FADEOUT 1 0 0 1 0 0 0"]
    short_clip = MontageClip("/rushes/day1.wav", 12.5, 0.4, 3.0, 0.0, "Oui.")
    assert fade_lines(1.0, short_clip) == ["FADEIN 1 0.2 0 1 0 0 0", "FADEOUT 1 0.2 0 1 0 0 0"]


def test_the_sound_design_folder_comes_after_the_characters():
    sounds = MontageFolder(
        "Sound design",
        tracks=(
            MontageTrack("Sound 1", (_clip("/sounds/door.wav", name="[Door]"),)),
            MontageTrack("Sound 2", (), is_muted=True),
        ),
    )
    plan = MontagePlan(_plan().character_folders, sound_design_folder=sounds)

    project_text = write_reaper_project(plan)

    assert _track_names_and_isbus(project_text)[-3:] == [
        ("Sound design", "1 1"),
        ("Sound 1", "0 0"),
        ("Sound 2", "2 -1"),
    ]
    assert 'FILE "/sounds/door.wav"' in project_text
