"""Tests for the actors of a project: casting, contacts, removal, merge."""

from easy_saga.core.project.project_actors import (
    find_actor,
    list_actor_characters,
    with_actor_added,
    with_actor_changed,
    with_actor_removed,
    with_character_actor,
)
from easy_saga.core.project.project_model import Actor, ActorContact
from project_actors_fixtures import _build_project


def test_an_actor_plays_several_characters():
    project, alice_id = with_actor_added(_build_project(), " Alice ")

    project = with_character_actor(project, "ch_1", alice_id)
    project = with_character_actor(project, "ch_3", alice_id)

    assert find_actor(project, alice_id).name == "Alice"
    assert [character.name for character in list_actor_characters(project, alice_id)] == ["Jerefa", "Zarbi"]


def test_contacts_and_notes_are_changed():
    project, alice_id = with_actor_added(_build_project(), "Alice")
    project = with_actor_changed(
        project,
        Actor(
            alice_id,
            "Alice D.",
            (ActorContact("Discord", "alice#1234"), ActorContact("Mail", "alice@example.org")),
            "Free on weekends",
        ),
    )

    changed_alice = find_actor(project, alice_id)
    assert changed_alice.name == "Alice D."
    assert [contact.kind for contact in changed_alice.contacts] == ["Discord", "Mail"]


def test_removing_an_actor_uncasts_their_characters():
    project, alice_id = with_actor_added(_build_project(), "Alice")
    project = with_character_actor(project, "ch_1", alice_id)

    project = with_actor_removed(project, alice_id)

    assert project.actors == ()
    assert all(character.actor_id == "" for character in project.characters)
