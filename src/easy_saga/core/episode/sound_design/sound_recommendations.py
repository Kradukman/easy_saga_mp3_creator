"""The sounds proposed for each sound cue of an episode, and the user's choices: saved with the episode.

A cue is a sound-design line of the script ("Bruit : porte qui grince"). Its recommendations are found by their line:
the same index and text; else, the script having changed, the nearest line with the same text. Recommendations whose
line is gone are kept (the line may come back with an undo) but shown nowhere.

Each sound is "to use" by default: the montage will place the sounds to use (later). A sound the user removed is
remembered, so it is never proposed again for that cue.
"""

from dataclasses import dataclass, replace

from easy_saga.core.episode.script.line_anchor import find_anchored_index


@dataclass(frozen=True)
class RecommendedSound:
    """A sound of the library (or a file the user dropped) for a cue.

    Attributes:
        path: The audio file.
        score: How close it is to the cue (0–1, the library's ranking); None: added by the user.
        to_use: The montage will use it (on by default).
    """

    path: str
    score: float | None
    to_use: bool = True

    @property
    def is_added_by_user(self) -> bool:
        """True when the user added the sound (it has no score)."""
        return self.score is None


@dataclass(frozen=True)
class CueRecommendations:
    """The recommendations of one cue (its line when last saved), and the sounds the user removed from them."""

    line_index: int
    line_text: str
    sounds: tuple[RecommendedSound, ...] = ()
    removed_paths: tuple[str, ...] = ()

    def count_to_use(self) -> int:
        """The number of sounds chosen for the montage."""
        return sum(sound.to_use for sound in self.sounds)

    def list_paths(self) -> list[str]:
        """The paths of the recommended sounds, in order."""
        return [sound.path for sound in self.sounds]

    def with_suggestions(self, suggested: list[tuple[str, float]]) -> "CueRecommendations":
        """Suggest again: the new best sounds replace the earlier suggestions (a sound still suggested keeps its "to
        use"); the sounds the user added stay, first."""
        to_use_by_path = {sound.path: sound.to_use for sound in self.sounds}
        added_sounds = tuple(sound for sound in self.sounds if sound.is_added_by_user)
        added_paths = {sound.path for sound in added_sounds}
        suggested_sounds = tuple(
            RecommendedSound(path, score, to_use_by_path.get(path, True))
            for path, score in suggested
            if path not in added_paths
        )
        return replace(self, sounds=added_sounds + suggested_sounds)

    def with_more(self, suggested: list[tuple[str, float]]) -> "CueRecommendations":
        """Suggest others: these sounds are added after the ones listed."""
        listed_paths = set(self.list_paths())
        new_sounds = tuple(RecommendedSound(path, score) for path, score in suggested if path not in listed_paths)
        return replace(self, sounds=self.sounds + new_sounds)

    def with_added(self, paths: list[str]) -> "CueRecommendations":
        """Sounds the user dropped: added to use. One already listed stays where it is, now the user's: suggesting again
        keeps it."""
        added_sounds = {path: RecommendedSound(path, None) for path in paths}
        kept_sounds = tuple(added_sounds.get(sound.path, sound) for sound in self.sounds)
        listed_paths = set(self.list_paths())
        new_sounds = tuple(sound for path, sound in added_sounds.items() if path not in listed_paths)
        removed_paths = tuple(path for path in self.removed_paths if path not in added_sounds)
        return replace(self, sounds=kept_sounds + new_sounds, removed_paths=removed_paths)

    def with_to_use(self, path: str, to_use: bool) -> "CueRecommendations":
        """The recommendations with one sound chosen or not for the montage."""
        sounds = tuple(replace(sound, to_use=to_use) if sound.path == path else sound for sound in self.sounds)
        return replace(self, sounds=sounds)

    def without(self, path: str) -> "CueRecommendations":
        """The user removed this sound: never proposed again for this cue."""
        sounds = tuple(sound for sound in self.sounds if sound.path != path)
        return replace(self, sounds=sounds, removed_paths=tuple(dict.fromkeys((*self.removed_paths, path))))


def find_cue_recommendations(
    all_recommendations: tuple[CueRecommendations, ...], line_index: int, line_text: str
) -> CueRecommendations | None:
    """The recommendations of the cue on this line: same index and text, else the nearest saved line with this text
    (a script line may hold several cues, told apart by their text)."""
    saved_by_index = {saved.line_index: saved for saved in all_recommendations if saved.line_text == line_text}
    texts_by_index = dict.fromkeys(saved_by_index, line_text)
    found_index = find_anchored_index(line_index, line_text, texts_by_index)
    return saved_by_index[found_index] if found_index is not None else None


def put_cue_recommendations(
    all_recommendations: tuple[CueRecommendations, ...], cue_recommendations: CueRecommendations
) -> tuple[CueRecommendations, ...]:
    """Save a cue's recommendations, at its line now (in place of the ones found for it)."""
    found = find_cue_recommendations(all_recommendations, cue_recommendations.line_index, cue_recommendations.line_text)
    kept = tuple(recommendations for recommendations in all_recommendations if recommendations is not found)
    return (*kept, cue_recommendations)


# ----- Saving -----------------------------------------------------------------


def sound_recommendations_to_json(all_recommendations: tuple[CueRecommendations, ...]) -> list[dict]:
    """The recommendations as JSON values, for the episode file."""
    return [
        {
            "line_index": recommendations.line_index,
            "line_text": recommendations.line_text,
            "sounds": [
                {"path": sound.path, "score": sound.score, "to_use": sound.to_use} for sound in recommendations.sounds
            ],
            "removed_paths": list(recommendations.removed_paths),
        }
        for recommendations in all_recommendations
    ]


def sound_recommendations_from_json(json_recommendations: object) -> tuple[CueRecommendations, ...]:
    """The saved recommendations (an episode saved before them has none)."""
    if not isinstance(json_recommendations, list):
        return ()
    return tuple(
        CueRecommendations(
            line_index=int(json_cue["line_index"]),
            line_text=str(json_cue["line_text"]),
            sounds=tuple(
                RecommendedSound(
                    str(json_sound["path"]),
                    None if json_sound.get("score") is None else float(json_sound["score"]),
                    bool(json_sound.get("to_use", True)),
                )
                for json_sound in json_cue.get("sounds", [])
            ),
            removed_paths=tuple(str(path) for path in json_cue.get("removed_paths", [])),
        )
        for json_cue in json_recommendations
    )
