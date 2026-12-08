"""The tags an episode is proposed: its own from the project, the saga's from the closest earlier tagged episode."""

from easy_saga.core.episode.finish.episode_tags import EpisodeTags, fill_empty_tags, prefill_tags


def test_the_episode_gets_its_title_number_actors_and_the_project_as_album():
    tags = prefill_tags("La sorcière", 5, 8, [None] * 5, "Rémi sans amis", ["Fox", "Zoé", "Fox", ""])

    assert tags == EpisodeTags(
        title="La sorcière", album="Rémi sans amis", track_number=6, track_total=8, actors=("Fox", "Zoé")
    )


def test_the_sagas_tags_come_from_the_closest_earlier_tagged_episode():
    older = EpisodeTags(title="Épisode 1", artist="Ancien auteur", album="Rémi", year="2024", genre="Podcast")
    closer = EpisodeTags(title="Épisode 2", artist="Piwil", album="Rémi sans amis", year="2025", cover_path="/c.jpg")

    tags = prefill_tags("Épisode 4", 3, 8, [older, closer, None], "Projet 646", ["Fox"])

    assert (tags.title, tags.track_number) == ("Épisode 4", 4)  # never the earlier episode's own
    assert (tags.artist, tags.album, tags.year, tags.cover_path) == ("Piwil", "Rémi sans amis", "2025", "/c.jpg")
    assert tags.genre == ""  # empty in the closest one: not looked for further back


def test_filling_keeps_what_the_user_wrote():
    users_tags = EpisodeTags(title="Mon titre", genre="")
    proposed = EpisodeTags(title="Épisode 4", genre="Audio drama", track_number=4)

    assert fill_empty_tags(users_tags, proposed) == EpisodeTags(title="Mon titre", genre="Audio drama", track_number=4)
