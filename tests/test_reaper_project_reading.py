"""Reading a Reaper project to change it: tracks, items, folders, settings, and the text written back unchanged."""

import pytest

from easy_saga.core.episode.montage.montage_model import MontageClip, MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.reaper.reaper_project_reading import (
    TrackNode,
    build_empty_track,
    build_track_tree,
    read_reaper_project,
    rebuild_tracks,
    write_reaper_project_text,
)

# A track as Reaper writes it: settings, an effect, an automation, a receive, then its item (with a sub-chunk).
_REAPER_TEXT = """<REAPER_PROJECT 0.1 "7.0/macOS-arm64" 1700000000
  RIPPLE 0
  <NOTES 0 2
    |a note
  >
  <TRACK {AAAA}
    NAME 'Joe "the" 1'
    PEAKCOL 16576
    ISBUS 1 1
    MUTESOLO 1 0 0
    <FXCHAIN
      SHOW 0
      <VST "VST: ReaEQ (Cockos)" reaeq.vst.dylib 0 "" 1919247729<5653547265657172656165>
        bWVzc2FnZQ==
      >
    >
    <VOLENV2
      ACT 1 -1
      PT 0 1 0
    >
    <ITEM
      POSITION 3.5
      LENGTH 2
      <SOURCE WAVE
        FILE "/rushes/day1.wav"
      >
    >
  >
  <TRACK {BBBB}
    NAME Neli
    ISBUS 2 -1
    MUTESOLO 0 0 0
    AUXRECV 0 0 1 0 0 0 0 0 0 -1:U 4177951 -1 ''
  >
  <EXTENSIONS
  >
>
"""


def test_a_project_read_then_written_is_the_same_text():
    assert write_reaper_project_text(read_reaper_project(_REAPER_TEXT)) == _REAPER_TEXT


def test_a_track_has_its_name_depth_items_and_receives():
    joe, neli = read_reaper_project(_REAPER_TEXT).tracks

    assert (joe.name, joe.depth_change, neli.name, neli.depth_change) == ('Joe "the" 1', 1, "Neli", -1)
    assert [(item.position, item.length, item.end) for item in joe.items] == [(3.5, 2.0, 5.5)]
    assert joe.items[0].lines[-1].strip() == ">"
    assert neli.receive_sources == (0,)


def test_effects_automation_and_receives_are_extras_a_plain_track_has_none():
    joe, neli = read_reaper_project(_REAPER_TEXT).tracks
    plain = read_reaper_project(write_reaper_project(_plan())).tracks[-1]

    assert joe.has_own_extras and neli.has_own_extras and not plain.has_own_extras


def test_settings_are_changed_in_place():
    joe = read_reaper_project(_REAPER_TEXT).tracks[0]

    changed = joe.with_name("Joe 1").with_unmuted().with_depth_change(-2)

    assert (changed.name, changed.depth_change) == ("Joe 1", -2)
    assert '    NAME "Joe 1"' in changed.lines and "    MUTESOLO 0 0 0" in changed.lines
    assert "    ISBUS 2 -2" in changed.lines


def test_receives_follow_their_track_or_go_with_it():
    neli = read_reaper_project(_REAPER_TEXT).tracks[1]

    assert neli.with_receive_sources({0: 4}).receive_sources == (4,)
    assert neli.with_receive_sources({}).receive_sources == ()


def test_the_folders_are_a_tree():
    tracks = read_reaper_project(write_reaper_project(_plan())).tracks

    assert [track.name for track in tracks] == ["Characters", "Joe", "Good take", "Good take 1", "Good take 2", "Neli"]
    assert build_track_tree(tracks) == (
        TrackNode(0, (TrackNode(1, (TrackNode(2, (TrackNode(3), TrackNode(4))),)), TrackNode(5))),
    )


@pytest.mark.parametrize("text", ["", "hello\n", '<REAPER_PROJECT 0.1 "7.0" 0\n  <TRACK\n'])
def test_a_text_that_is_not_a_reaper_project_is_refused(text):
    with pytest.raises(ValueError):
        read_reaper_project(text)


def _plan():
    clip = MontageClip("/rushes/day1.wav", 0.0, 1.0, 0.0, 0.0, "Hello.")
    good_takes = MontageFolder(
        "Good take", tracks=(MontageTrack("Good take 1", (clip,)), MontageTrack("Good take 2", ()))
    )
    characters = MontageFolder("Characters", (MontageFolder("Joe", (good_takes,)),), (MontageTrack("Neli", ()),))
    return MontagePlan(characters, 0.25)


def test_tracks_rebuilt_in_a_new_order_get_their_folders_and_their_receives_follow():
    joe, neli = read_reaper_project(_REAPER_TEXT).tracks
    new_folder = build_empty_track("Places")

    rebuilt = rebuild_tracks([(None, new_folder, 1), (1, neli, 0), (0, joe, -1)])

    assert [track.name for track in rebuilt] == ["Places", "Neli", 'Joe "the" 1']
    assert [track.depth_change for track in rebuilt] == [1, 0, -1]
    assert rebuilt[1].receive_sources == (2,)  # Joe, sent to Neli, is now the third track
