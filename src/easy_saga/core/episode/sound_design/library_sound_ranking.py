"""Which sounds of the library fit a sound cue: CLAP compares the cue's words with each analysed sound.

A sound's closeness to one of the cue's words ("door") is half how alike CLAP finds the word and the sound itself
(its saved audio vector), half how alike the word is to the sound's closest tag or file-name word (text to text). On
the user's library: "door" → the three door sounds, "explosion" → quake_explode and EXPLOD1, "sword" → the swords.

A sound under `SIMILAR_ENOUGH` is never proposed ("ladder", with no ladder in the library, finds nothing: about
0.57 at best, where real matches are 0.62–0.78). A cue with several words ("pas, échelle, cockpit") takes the best
sound of each word in turn, so each word has its sound.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy

from easy_saga.core.application.sound_library.library_scan import LibraryFolder
from easy_saga.core.application.sound_library.sound_tag_fusion import FusionSettings
from easy_saga.core.application.sound_library.sound_tagging import build_library_tagging

TextsEmbedder = Callable[[list[str]], list[list[float]]]  # CLAP's text vectors (normalised), cached

SIMILAR_ENOUGH = 0.6
SUGGESTED_COUNT = 3  # sounds proposed at a time (at least one per word of the cue)


@dataclass(frozen=True)
class CandidateSound:
    """An analysed sound of the library, as the ranking reads it.

    Attributes:
        path: The audio file.
        audio_vector: Its CLAP vector (normalised, from its analysis).
        word_vectors: The CLAP vectors of its tags and file-name words (normalised).
    """

    path: str
    audio_vector: tuple[float, ...]
    word_vectors: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class LibrarySearch:
    """What a search of the library found (path, score), and how many sounds it could compare (0: none analysed)."""

    found: list[tuple[str, float]]
    analysed_count: int


def search_library(
    library_folders: list[LibraryFolder],
    fusion_settings: FusionSettings,
    embed_texts: TextsEmbedder,
    query_words: tuple[str, ...],
    excluded_paths: set[str],
) -> LibrarySearch:
    """Background task: the best sounds of the library for the cue's English words (`SUGGESTED_COUNT`, at least one
    per word), the excluded ones left out."""
    tagging = build_library_tagging(library_folders, fusion_settings)
    sounds = [sound for folder in library_folders for sound in folder.list_all_audio_files() if sound.analysis]
    words_by_path = {
        str(sound.path): list(dict.fromkeys([*tagging.get_tags(sound), *sound.analysis.name_words])) for sound in sounds
    }
    all_words = list(dict.fromkeys(word for words in words_by_path.values() for word in words))
    vectors_by_word = dict(zip(all_words, embed_texts(all_words), strict=True)) if all_words else {}
    candidates = [
        CandidateSound(
            str(sound.path),
            sound.analysis.clap_vector,
            tuple(tuple(vectors_by_word[word]) for word in words_by_path[str(sound.path)]),
        )
        for sound in sounds
    ]
    query_vectors = embed_texts(list(query_words)) if query_words else []
    count = max(SUGGESTED_COUNT, len(query_words))
    return LibrarySearch(rank_library_sounds(query_vectors, candidates, excluded_paths, count), len(sounds))


def rank_library_sounds(
    query_vectors: list[list[float]],
    candidates: list[CandidateSound],
    excluded_paths: set[str],
    count: int,
) -> list[tuple[str, float]]:
    """The `count` best sounds (path, score) close enough to the cue's words (one vector per word), the excluded ones
    left out; the words take turns: the best of the first word, the best of the second, …"""
    if not query_vectors or not candidates:
        return []
    scores_by_word = _score_candidates(numpy.array(query_vectors), candidates)
    rankings = []
    for word_scores in scores_by_word:
        order = numpy.argsort(-word_scores, kind="stable")
        rankings.append([(candidates[index].path, float(word_scores[index])) for index in order])
    return _take_in_turn(rankings, excluded_paths, count)


def _score_candidates(query_matrix: numpy.ndarray, candidates: list[CandidateSound]) -> numpy.ndarray:
    """Scores (words × sounds): ½ word ↔ audio + ½ word ↔ closest tag."""
    audio_matrix = numpy.array([candidate.audio_vector for candidate in candidates])
    audio_scores = query_matrix @ audio_matrix.T
    tag_scores = numpy.zeros_like(audio_scores)
    for sound_index, candidate in enumerate(candidates):
        if candidate.word_vectors:
            tag_scores[:, sound_index] = (query_matrix @ numpy.array(candidate.word_vectors).T).max(axis=1)
    return (audio_scores + tag_scores) / 2


def _take_in_turn(
    rankings: list[list[tuple[str, float]]], excluded_paths: set[str], count: int
) -> list[tuple[str, float]]:
    taken: list[tuple[str, float]] = []
    taken_paths = set(excluded_paths)
    positions = [0] * len(rankings)
    while len(taken) < count:
        is_any_taken = False
        for word_number, ranking in enumerate(rankings):
            while positions[word_number] < len(ranking) and ranking[positions[word_number]][0] in taken_paths:
                positions[word_number] += 1
            if positions[word_number] == len(ranking) or len(taken) == count:
                continue
            path, score = ranking[positions[word_number]]
            if score < SIMILAR_ENOUGH:
                continue
            taken.append((path, score))
            taken_paths.add(path)
            is_any_taken = True
        if not is_any_taken:
            break
    return taken
