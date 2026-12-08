"""Every take of the rushes (Rushes ▸ Takes): all kinds, in dialog then recording order, with their score."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.character_takes import list_rush_clips
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

DIALOGS = (
    DialogLine(2, "LEIA", "SCÈNE 1", "Aidez-moi, Obi-Wan."),
    DialogLine(4, "JOSEPHE", "SCÈNE 1", "Qui est là ?"),
    DialogLine(6, "LEIA", "SCÈNE 1", "Vous êtes mon seul espoir."),
)


def _rush(path, *clips):
    """clips: (text, dialog index or None, kind)"""
    segments = tuple(SubtitleSegment(float(row), row + 0.8, text) for row, (text, _, _) in enumerate(clips))
    marks = tuple(
        ClipMarks(ClipLink(DIALOGS[dialog].line_index, DIALOGS[dialog].text) if dialog is not None else None, kind)
        for _, dialog, kind in clips
    )
    return RushTranscript(path, "fr", 1, 1, segments, marks)


RUSHES = (
    _rush(
        "/r/one.wav",
        ("Vous êtes mon seul espoir.", 2, TakeKind.GOOD),
        ("Qui est là ?", 1, TakeKind.GOOD),
        ("Aidez-moi", 0, TakeKind.BAD),
        ("Pardon, je recommence", 0, TakeKind.BLOOPER),  # set aside, but still Leia's
    ),
    _rush("/r/two.wav", ("Aidez-moi, Obi-Wan.", 0, None), ("Bon, on enchaîne", None, TakeKind.NOT_A_TAKE)),
)


def test_every_linked_clip_in_dialog_then_recording_order():
    all_takes = list_rush_clips(RUSHES, DIALOGS)
    assert [take.speaker for take in all_takes].count("JOSEPHE") == 1
    takes = [take for take in all_takes if take.speaker == "LEIA"]
    assert [(take.rush_path, take.row) for take in takes] == [
        ("/r/one.wav", 2),
        ("/r/one.wav", 3),
        ("/r/two.wav", 0),
        ("/r/one.wav", 0),
    ]
    assert [take.kind for take in takes] == [TakeKind.BAD, TakeKind.BLOOPER, None, TakeKind.GOOD]
    assert takes[2].similarity == 1.0 and takes[0].similarity < 1.0


def test_a_dialog_moved_by_script_edits_keeps_its_takes():
    moved_dialogs = (DialogLine(10, "LEIA", "SCÈNE 1", "Aidez-moi, Obi-Wan."),) + DIALOGS[1:]
    assert len([take for take in list_rush_clips(RUSHES, moved_dialogs) if take.speaker]) == 5


def test_the_clips_linked_to_no_dialog_come_last_without_dialog_nor_score():
    *_linked, unlinked = list_rush_clips(RUSHES, DIALOGS)
    assert (unlinked.rush_path, unlinked.row, unlinked.text) == ("/r/two.wav", 1, "Bon, on enchaîne")
    assert unlinked.dialog_line is None and unlinked.speaker is None and unlinked.similarity is None


def test_a_clip_linked_to_no_dialog_gets_the_one_character_its_voice_plays():
    rush = RushTranscript(
        "/r/three.wav",
        "fr",
        1,
        1,
        (
            SubtitleSegment(0.0, 1.0, "Aidez-moi, Obi-Wan."),
            SubtitleSegment(2.0, 3.0, "Qui est là ?"),
            SubtitleSegment(4.0, 5.0, "Oh, Mathieu !"),
            SubtitleSegment(6.0, 7.0, "Ça alors."),
        ),
        (
            ClipMarks(ClipLink(2, DIALOGS[0].text), TakeKind.GOOD, voice=1),
            ClipMarks(ClipLink(4, DIALOGS[1].text), TakeKind.GOOD, voice=2),
            ClipMarks(None, TakeKind.IMPROVISATION, voice=1),
            ClipMarks(None, TakeKind.NOT_A_TAKE, voice=3),  # a voice of no take: no character
        ),
    )

    takes = {take.text: take for take in list_rush_clips((rush,), DIALOGS)}

    assert (takes["Oh, Mathieu !"].speaker, takes["Oh, Mathieu !"].is_speaker_from_voice) == ("LEIA", True)
    assert takes["Ça alors."].speakers == ()
    assert not takes["Qui est là ?"].is_speaker_from_voice


def test_a_good_take_of_a_part_carries_its_part_and_an_attempt_its_whole_dialog():
    rush = RushTranscript(
        "/r/four.wav",
        "fr",
        1,
        1,
        (SubtitleSegment(0.0, 1.0, "Vous êtes"), SubtitleSegment(2.0, 3.0, "Vous êtes mon seul espoir.")),
        (
            ClipMarks(ClipLink(6, DIALOGS[2].text, (0, 1)), TakeKind.BAD),
            ClipMarks(ClipLink(6, DIALOGS[2].text, (0, 4)), TakeKind.GOOD),
        ),
    )

    attempt, good_part = list_rush_clips((rush,), DIALOGS)

    assert (attempt.part, good_part.part) == (None, (0, 4))
