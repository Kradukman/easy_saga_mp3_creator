"""The shared listener of every dictation, with a fake microphone, phrase cutting and speech model.

The cutting rules are test_phrase_detection's; here: pieces then the whole phrase given in order, pieces waiting
joined, stop finishing what was said, cancel dropping it, a silent microphone, no model, no microphone.
"""

import numpy
import pytest

from dictation_fakes import LAST_PIECE, PIECE, WHOLE_PHRASE, FakeMicrophone, install_fake_speech, say
from easy_saga.ui.common import phrase_listener as phrase_listener_module
from easy_saga.ui.common.phrase_listener import PhraseListener


@pytest.fixture
def fake_speech(monkeypatch):
    return install_fake_speech(monkeypatch)


def _listen(qtbot) -> tuple[PhraseListener, list, list]:
    phrase_listener = PhraseListener()
    pieces, phrases = [], []
    phrase_listener.piece_heard.connect(lambda number, text: pieces.append((number, text)))
    phrase_listener.phrase_heard.connect(lambda number, text: phrases.append((number, text)))
    assert phrase_listener.start("fr", "Joe, Léa.", 2.0) is None
    return phrase_listener, pieces, phrases


def test_a_phrase_comes_in_pieces_then_heard_again_whole(qtbot, fake_speech):
    phrase_listener, pieces, phrases = _listen(qtbot)
    say(phrase_listener, PIECE, 2)
    qtbot.waitUntil(lambda: len(pieces) == 1)
    say(phrase_listener, LAST_PIECE, 3)
    qtbot.waitUntil(lambda: len(phrases) == 1)
    assert pieces == [(1, "w2")]
    assert phrases == [(1, "w5")]  # the whole phrase (2 + 3 tenths), not its last piece
    assert fake_speech.calls[0] == (3200, "fr", "Joe, Léa.")
    assert not phrase_listener.is_busy()


def test_the_next_piece_is_heard_after_the_words_before_it(qtbot, fake_speech):
    phrase_listener, pieces, _phrases = _listen(qtbot)
    say(phrase_listener, PIECE, 2)
    qtbot.waitUntil(lambda: len(pieces) == 1)
    say(phrase_listener, PIECE, 1)
    qtbot.waitUntil(lambda: len(pieces) == 2)
    assert pieces[-1] == (1, "w2 w1")  # the phrase's words so far
    assert fake_speech.calls[-1][2] == "Joe, Léa. w2"


def test_a_short_phrase_is_heard_once(qtbot, fake_speech):
    phrase_listener, pieces, phrases = _listen(qtbot)
    say(phrase_listener, WHOLE_PHRASE, 4)
    qtbot.waitUntil(lambda: len(phrases) == 1)
    assert pieces == [] and len(fake_speech.calls) == 1


def test_stopping_still_gives_what_was_said(qtbot, fake_speech):
    phrase_listener, _pieces, phrases = _listen(qtbot)
    say(phrase_listener, PIECE, 3)
    phrase_listener.stop()
    assert not phrase_listener.is_on()
    qtbot.waitUntil(lambda: len(phrases) == 1)
    assert phrases == [(1, "w3")]


def test_cancelling_drops_what_was_said(qtbot, fake_speech):
    phrase_listener, pieces, phrases = _listen(qtbot)
    say(phrase_listener, WHOLE_PHRASE, 2)
    phrase_listener.cancel()
    qtbot.waitUntil(lambda: not phrase_listener._is_transcribing)
    assert pieces == [] and phrases == []


def test_phrases_are_numbered_across_starts(qtbot, fake_speech):
    phrase_listener, _pieces, phrases = _listen(qtbot)
    say(phrase_listener, WHOLE_PHRASE, 1)
    phrase_listener.stop()
    assert phrase_listener.get_next_phrase_number() == 2
    phrase_listener.start("fr", "", None)
    say(phrase_listener, WHOLE_PHRASE, 2)
    qtbot.waitUntil(lambda: len(phrases) == 2)
    assert phrases == [(1, "w1"), (2, "w2")]


def test_a_silent_microphone_stops_listening_saying_why(qtbot, fake_speech):
    phrase_listener, _pieces, _phrases = _listen(qtbot)
    with qtbot.waitSignal(phrase_listener.stopped) as stopped:
        for _tenth in range(31):  # 3.1 s of zeros
            phrase_listener._microphone.samples_heard.emit(numpy.zeros(1600, dtype=numpy.float32))
    assert "microphone" in stopped.args[0]
    assert not phrase_listener.is_on()


def test_without_the_model_or_a_microphone_it_says_why(qtbot, fake_speech, monkeypatch):
    FakeMicrophone.is_present = False
    assert PhraseListener().start(None, "", None) == "No microphone found."
    monkeypatch.setattr(phrase_listener_module, "is_speech_model_downloaded", lambda: False)
    assert "Tools ▸ Rush analysis" in PhraseListener().start(None, "", None)
