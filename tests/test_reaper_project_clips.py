"""The heard clips of a Reaper project: place, length, audio file, offset; muted tracks, folders, clips left out."""

from pathlib import Path

from easy_saga.core.reaper.reaper_project_clips import ProjectClip, list_heard_clips
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project


def _item(position, length, offset, path, name, is_muted=False):
    mute = ["      MUTE 1 0"] if is_muted else []
    return [
        "    <ITEM",
        f"      POSITION {position}",
        f"      LENGTH {length}",
        *mute,
        f"      SOFFS {offset}",
        f'      NAME "{name}"',
        "      <SOURCE WAVE",
        f'        FILE "{path}"',
        "      >",
        "    >",
    ]


def _track(name, isbus, items=(), is_muted=False):
    mute = ["    MUTESOLO 1 0 0"] if is_muted else []
    return [
        "  <TRACK",
        f'    NAME "{name}"',
        f"    ISBUS {isbus}",
        *mute,
        *[line for item in items for line in item],
        "  >",
    ]


PROJECT_TEXT = "\n".join(
    [
        '<REAPER_PROJECT 0.1 "7.0" 0',
        *_track("Joe", "1 1"),
        *_track(
            "Joe 1",
            "0 0",
            [
                _item(10, 2, 3.5, "/rushes/day1.wav", "Good: Hello."),
                _item(1, 1, 0, "/rushes/day1.wav", "Bad: Hi.", is_muted=True),
            ],
        ),
        *_track("Joe 2", "2 -1", [_item(10, 2, 7, "/rushes/day1.wav", "Good: Hello.")], is_muted=True),
        *_track("Ann", "1 1", is_muted=True),
        *_track("Ann 1", "2 -1", [_item(20, 1, 0, "/rushes/day2.wav", "Good: Yes.")]),
        *_track("Music", "0 0", [_item(0, 30, 0, "/music/theme.wav", "theme")]),
        ">",
    ]
)


def test_only_heard_clips_are_listed_in_project_order_with_their_file_and_offset():
    clips = list_heard_clips(read_reaper_project(PROJECT_TEXT))

    assert clips == [
        ProjectClip(0.0, 30.0, "/music/theme.wav", 0.0, "theme"),
        ProjectClip(10.0, 2.0, "/rushes/day1.wav", 3.5, "Good: Hello."),
    ]  # a muted clip, a muted track and the tracks of a muted folder are not heard
    assert clips[1].end == 12.0


def test_a_file_named_alone_is_resolved_from_the_projects_folder(tmp_path):
    project_text = "\n".join(
        ['<REAPER_PROJECT 0.1 "7.0" 0', *_track("Joe", "0 0", [_item(1, 2, 0, "C3PO.aiff", "Good: Hi.")]), ">"]
    )
    absolute_rush_path = str(Path(tmp_path.anchor, "rushes", "C3PO.aiff"))  # "C:\\rushes\\…" on Windows
    absolute_text = project_text.replace('"C3PO.aiff"', f'"{absolute_rush_path}"')

    (clip,) = list_heard_clips(read_reaper_project(project_text), tmp_path)
    (absolute_clip,) = list_heard_clips(read_reaper_project(absolute_text), tmp_path)
    (as_written,) = list_heard_clips(read_reaper_project(project_text))

    assert clip.source_path == str(tmp_path / "C3PO.aiff")  # the rush's full path: its transcript is found
    assert absolute_clip.source_path == absolute_rush_path and as_written.source_path == "C3PO.aiff"
