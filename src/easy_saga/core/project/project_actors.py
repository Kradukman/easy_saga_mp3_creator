"""Actors of the saga: who voices which character, and how to reach them.

An actor plays several characters; a character has one actor ("" when not cast yet).
All changes return a new Project (the project stays immutable).
"""

from dataclasses import replace

from easy_saga.core.project.project_model import ACTOR_ID_PREFIX, Actor, Project, ProjectCharacter, build_new_id

# Contact kinds proposed in the actor form (any other text is accepted).
SUGGESTED_CONTACT_KINDS = ("Discord", "Mail", "Forum PM", "Phone", "Other")


def with_actor_added(project: Project, name: str) -> tuple[Project, str]:
    """A new actor; returns the project and the new actor's id."""
    actor = Actor(build_new_id(ACTOR_ID_PREFIX), name.strip())
    return replace(project, actors=project.actors + (actor,)), actor.actor_id


def with_actor_changed(project: Project, changed_actor: Actor) -> Project:
    """Replace the actor with the same id (name, contacts, notes)."""
    actors = tuple(changed_actor if actor.actor_id == changed_actor.actor_id else actor for actor in project.actors)
    return replace(project, actors=actors)


def with_actor_removed(project: Project, actor_id: str) -> Project:
    """Remove an actor; the characters they played are not cast any more."""
    characters = tuple(
        replace(character, actor_id="") if character.actor_id == actor_id else character
        for character in project.characters
    )
    actors = tuple(actor for actor in project.actors if actor.actor_id != actor_id)
    return replace(project, actors=actors, characters=characters)


def with_character_actor(project: Project, character_id: str, actor_id: str) -> Project:
    """Cast a character ("" removes their actor)."""
    characters = tuple(
        replace(character, actor_id=actor_id) if character.character_id == character_id else character
        for character in project.characters
    )
    return replace(project, characters=characters)


def list_actor_characters(project: Project, actor_id: str) -> list[ProjectCharacter]:
    """The characters this actor plays, in project order."""
    return [character for character in project.characters if actor_id and character.actor_id == actor_id]


def find_actor(project: Project, actor_id: str) -> Actor | None:
    """The project's actor of that id, or None."""
    return next((actor for actor in project.actors if actor.actor_id == actor_id), None)
