"""The tags of the finished episode's MP3: written, read back, emptied; the sound and other tools' tags untouched."""

from pathlib import Path

import numpy
import pytest
import soundfile
from mutagen.id3 import ID3, TXXX

from easy_saga.core.episode.finish.episode_tags import EpisodeTags
from easy_saga.core.episode.finish.mp3_tags import (
    UnsupportedTagFormatError,
    is_taggable,
    read_mp3_tags,
    write_mp3_tags,
)

_TAGS = EpisodeTags(
    title="Épisode 6 – La sorcière",
    artist="Cyril « Piwil » Plisnier",
    album="Rémi sans amis",
    track_number=6,
    track_total=8,
    year="2026",
    genre="Audio drama",
    actors=("Fox", "Zoé"),
    comment="Rémi rencontre une vieille dame.",
)


@pytest.fixture
def mp3_path(tmp_path: Path) -> Path:
    audio_path = tmp_path / "Episode 6.mp3"
    soundfile.write(str(audio_path), numpy.zeros(44100, dtype="float32"), 44100, format="MP3")
    return audio_path


def test_tags_are_written_and_read_back(mp3_path: Path, tmp_path: Path):
    cover_path = tmp_path / "cover.png"
    cover_path.write_bytes(b"\x89PNG fake picture")

    write_mp3_tags(mp3_path, EpisodeTags(**{**_TAGS.__dict__, "cover_path": str(cover_path)}))

    assert read_mp3_tags(mp3_path) == _TAGS  # the cover is not read back as a path
    id3_tags = ID3(mp3_path)
    assert id3_tags.version[:2] == (2, 3)
    pictures = id3_tags.getall("APIC")
    assert pictures[0].data == b"\x89PNG fake picture" and pictures[0].mime == "image/png"
    assert id3_tags["TPE2"].text == ["Cyril « Piwil » Plisnier"]
    assert soundfile.info(str(mp3_path)).frames > 0  # still sound


def test_an_emptied_tag_leaves_the_file_and_other_tools_tags_stay(mp3_path: Path):
    write_mp3_tags(mp3_path, _TAGS)
    other_tools_tags = ID3(mp3_path)
    other_tools_tags.add(TXXX(encoding=3, desc="REPLAYGAIN_TRACK_GAIN", text=["-6.2 dB"]))
    other_tools_tags.save(mp3_path, v2_version=3)

    write_mp3_tags(mp3_path, EpisodeTags(title="Épisode 6", track_number=6))

    assert read_mp3_tags(mp3_path) == EpisodeTags(title="Épisode 6", track_number=6)
    assert ID3(mp3_path)["TXXX:REPLAYGAIN_TRACK_GAIN"].text == ["-6.2 dB"]


def test_only_mp3_files_are_tagged(tmp_path: Path):
    wav_path = tmp_path / "Episode 6.wav"

    assert not is_taggable(wav_path) and is_taggable(Path("EPISODE.MP3"))
    with pytest.raises(UnsupportedTagFormatError):
        write_mp3_tags(wav_path, _TAGS)
