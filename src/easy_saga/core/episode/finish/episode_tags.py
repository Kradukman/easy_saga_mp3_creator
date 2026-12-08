"""The tags of the finished episode's audio file (MP3): what players show of it.

Some tags are the saga's and the same for every episode (author, album, genre, year, cover): they are taken from the
closest earlier episode that has tags. The others are the episode's own and come from the project: its title, its
number (its place among the project's episodes), its actors (who plays the characters who speak in it).
"""

from collections.abc import Sequence
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class EpisodeTags:
    """The tags written into the audio file ("" or None: not written).

    Attributes:
        title: The episode's title.
        artist: The author (shown as the artist by players).
        album: The saga (the series of episodes).
        track_number, track_total: The episode's number, and how many episodes the saga has.
        year: The year it is published ("2026").
        genre: "Audio drama", "Podcast"…
        actors: Who plays in the episode, in order.
        comment: A free text (a summary, the credits…).
        cover_path: The picture shown by players (a JPEG or PNG file; the file is not copied).
    """

    title: str = ""
    artist: str = ""
    album: str = ""
    track_number: int | None = None
    track_total: int | None = None
    year: str = ""
    genre: str = ""
    actors: tuple[str, ...] = ()
    comment: str = ""
    cover_path: str = ""


# The saga's tags: the same for every episode, taken from the episode before.
SHARED_TAG_NAMES = ("artist", "album", "year", "genre", "comment", "cover_path")


def prefill_tags(
    episode_title: str,
    episode_position: int,
    episode_count: int,
    earlier_episodes_tags: Sequence[EpisodeTags | None],
    project_name: str,
    actors: Sequence[str],
) -> EpisodeTags:
    """The tags an episode is proposed: its own from the project, the saga's from the closest earlier tagged episode.

    Args:
        episode_position: Its place among the project's episodes (from 0).
        earlier_episodes_tags: The tags of the episodes before it, in project order (None: never tagged).
        actors: The actors of the characters who speak in it (repeated names are kept once).
    """
    previous_tags = next((tags for tags in reversed(earlier_episodes_tags) if tags is not None), None)
    shared_values = {name: getattr(previous_tags, name) for name in SHARED_TAG_NAMES} if previous_tags else {}
    prefilled = EpisodeTags(
        title=episode_title,
        album=project_name,
        track_number=episode_position + 1,
        track_total=episode_count,
        actors=tuple(dict.fromkeys(actor for actor in actors if actor)),
    )
    return replace(prefilled, **{name: value for name, value in shared_values.items() if value})


def fill_empty_tags(tags: EpisodeTags, proposed_tags: EpisodeTags) -> EpisodeTags:
    """`tags` with its empty values taken from `proposed_tags` (the user's values are never replaced)."""
    filled_values = {
        tag_field.name: getattr(proposed_tags, tag_field.name)
        for tag_field in fields(EpisodeTags)
        if getattr(tags, tag_field.name) in ("", None, ())
    }
    return replace(tags, **filled_values)
