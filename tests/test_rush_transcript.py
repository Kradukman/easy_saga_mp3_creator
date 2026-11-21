"""A transcript stays valid while its audio file is unchanged."""

import os

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript, is_transcript_current


def test_a_transcript_is_current_until_its_file_changes_or_goes_away(tmp_path):
    rush_path = tmp_path / "take.wav"
    rush_path.write_bytes(b"audio")
    transcript = build_rush_transcript(rush_path, "fr", (SubtitleSegment(0.0, 1.0, "Bonjour."),))
    assert transcript.rush_path == str(rush_path)
    assert is_transcript_current(transcript)

    rush_path.write_bytes(b"other audio")
    assert not is_transcript_current(transcript)

    rush_path.write_bytes(b"audio")
    os.utime(rush_path, ns=(1, 1))
    assert not is_transcript_current(transcript)  # same size, other modification time

    rush_path.unlink()
    assert not is_transcript_current(transcript)
