"""What the project says about an episode for Finish ▸ Tags: its title and place among the episodes, the tags of the
episodes before it, the saga's name, the actors of the characters who speak in it."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtWidgets import QStackedWidget

from easy_saga.core.project.project_model import Actor
from easy_saga.ui.episode.episode_page import EpisodePage
from easy_saga.ui.episode.finish.tags_page import TagContext


@dataclass(frozen=True)
class ProjectIdentity:
    """The saga's name and its actors (given by the project controller)."""

    name: str = ""
    actors: Sequence[Actor] = ()


ProjectIdentityReader = Callable[[], ProjectIdentity]


def build_tag_context(pages: QStackedWidget, page: EpisodePage, read_identity: ProjectIdentityReader) -> TagContext:
    """The context of the episode shown by `page` among the episode `pages` (in the project's order)."""
    position = pages.indexOf(page)
    earlier_tags = [pages.widget(page_index).finish_section.tags_page.get_tags() for page_index in range(position)]
    identity = read_identity()
    actor_names = {actor.actor_id: actor.name for actor in identity.actors}
    actors = [actor_names.get(character.actor_id, "") for character in page.recording_setups.characters]
    return TagContext(
        episode_title=page.script_tab.get_title(),
        episode_position=max(0, position),
        episode_count=pages.count(),
        earlier_episodes_tags=earlier_tags,
        project_name=identity.name,
        actors=actors,
    )
