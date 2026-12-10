"""The montage's places choices: whether the places are added, how they are laid out, how the voices reach them.

Shown in Edit and Mix ▸ Before ▸ Places and in Settings ▸ Edit and Mix (one value, shown in both:
`montage_settings.py`). A layout or a routing never chosen shows "Ask when generating": the first Generate that needs
it asks (`ask_places_choices`, one question at a time) and remembers the answer, changed here later.
- Layout: a track per place in a Places folder, or one track for every place; or the same as folder tracks, the user
  adding their ambiance tracks inside (`PlacesLayout`);
- with one track (or folder): a Places folder around Characters, the voices going through the containers, or a
  Places track receiving a send from Characters (`OneTrackRouting`);
- with a track (or folder) per place: a send from Characters heard only in its place, always heard, or no send
  (`PlaceTrackRouting`).
"""

from collections.abc import Callable
from enum import Enum

from PySide6.QtCore import QCoreApplication, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QInputDialog, QLabel, QWidget

from easy_saga.core.episode.montage.montage_model import (
    MontagePlace,
    MontagePlacesOptions,
    OneTrackRouting,
    PlacesLayout,
    PlaceTrackRouting,
)
from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.montage_settings import (
    read_is_places_added,
    read_one_track_routing,
    read_place_track_routing,
    read_places_layout,
    save_is_places_added,
    save_one_track_routing,
    save_place_track_routing,
    save_places_layout,
)
from easy_saga.ui.common.retranslation import follow_changes


class MontagePlacesChoices(QWidget):
    """Add the places, their layout, and the routing of that layout."""

    choices_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.add_check_box = QCheckBox()
        self.add_check_box.toggled.connect(self._on_add_toggled)
        self.layout_combo = QComboBox()
        self.one_track_combo = QComboBox()
        self.track_combo = QComboBox()
        self.layout_label, self.one_track_label, self.track_label = QLabel(), QLabel(), QLabel()
        self._combos = {
            self.layout_combo: (PlacesLayout, save_places_layout),
            self.one_track_combo: (OneTrackRouting, save_one_track_routing),
            self.track_combo: (PlaceTrackRouting, save_place_track_routing),
        }
        for combo in self._combos:
            combo.activated.connect(lambda _index, combo=combo: self._on_combo_activated(combo))
        self._form = QFormLayout(self)
        self._form.setContentsMargins(0, 0, 0, 0)
        self._form.addRow(self.add_check_box)
        self._form.addRow(self.layout_label, self.layout_combo)
        self._form.addRow(self.one_track_label, self.one_track_combo)
        self._form.addRow(self.track_label, self.track_combo)
        link_form_labels(self._form)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_choices(self) -> None:
        """The choices as saved (they may have changed in the other place or when Generate asked them)."""
        self.add_check_box.blockSignals(True)
        self.add_check_box.setChecked(read_is_places_added())
        self.add_check_box.blockSignals(False)
        saved_choices = {
            self.layout_combo: read_places_layout(),
            self.one_track_combo: read_one_track_routing(),
            self.track_combo: read_place_track_routing(),
        }
        for combo, (choice_type, _save) in self._combos.items():
            self._fill_combo(combo, choice_type, saved_choices[combo])
        layout = saved_choices[self.layout_combo]
        self._form.setRowVisible(self.one_track_combo, layout is not None and layout.is_one_track)
        self._form.setRowVisible(self.track_combo, layout is not None and not layout.is_one_track)
        for combo in self._combos:
            combo.setEnabled(self.add_check_box.isChecked())

    def retranslate(self) -> None:
        self.add_check_box.setText(self.tr("Add the places"))
        self.layout_label.setText(self.tr("Places:"))
        self.one_track_label.setText(self.tr("Voices:"))
        self.track_label.setText(self.tr("Voices:"))
        self.show_saved_choices()

    def _fill_combo(self, combo: QComboBox, choice_type: type[Enum], saved_choice: Enum | None) -> None:
        """The choices of a kind, the saved one current; "Ask when generating" first while none is saved."""
        combo.clear()
        if saved_choice is None:
            combo.addItem(self.tr("Ask when generating"), None)
        for choice in choice_type:
            combo.addItem(describe_places_choice(choice), choice)
        combo.setCurrentIndex(max(0, combo.findData(saved_choice)) if saved_choice is not None else 0)

    def _on_combo_activated(self, combo: QComboBox) -> None:
        choice = combo.currentData()
        if choice is not None:
            _choice_type, save_choice = self._combos[combo]
            save_choice(choice)
        self.show_saved_choices()
        self.choices_changed.emit()

    def _on_add_toggled(self, is_checked: bool) -> None:
        save_is_places_added(is_checked)
        self.show_saved_choices()
        self.choices_changed.emit()


def describe_places_choice(choice: Enum) -> str:
    """What a layout or routing does, in the user's language."""
    texts: dict[Enum, Callable[[], str]] = {
        PlacesLayout.TRACK_PER_PLACE: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "One track per place, in a Places folder"
        ),
        PlacesLayout.ONE_TRACK: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "One track for every place, their effects one after the other"
        ),
        PlacesLayout.FOLDER_PER_PLACE: lambda: QCoreApplication.translate(
            "MontagePlacesChoices",
            "One folder track per place, in a Places folder: you add your ambiance tracks inside",
        ),
        PlacesLayout.ONE_FOLDER: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "One folder track for every place: you add your ambiance tracks inside"
        ),
        OneTrackRouting.AROUND_CHARACTERS: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "A Places folder around Characters: the voices go through the places' effects"
        ),
        OneTrackRouting.SEND: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "A Places track receiving a send from Characters"
        ),
        PlaceTrackRouting.SEND_AND_VOLUME: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "A send from Characters, heard only in its place"
        ),
        PlaceTrackRouting.SEND: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "A send from Characters, always heard (only the effects switch)"
        ),
        PlaceTrackRouting.NO_SEND: lambda: QCoreApplication.translate(
            "MontagePlacesChoices", "No send: I route the voices myself"
        ),
    }
    return texts[choice]()


def build_places_options(
    places: tuple[MontagePlace, ...], place_lines: PlaceLines | None
) -> MontagePlacesOptions | None:
    """The places for the montage as the user chose them; None when they are not added or the script has none. A
    choice never made counts as the first one (Generate asks it first: `ask_places_choices`)."""
    if not read_is_places_added() or not places or place_lines is None:
        return None
    return MontagePlacesOptions(
        places,
        place_lines,
        read_places_layout() or PlacesLayout.TRACK_PER_PLACE,
        read_one_track_routing() or OneTrackRouting.AROUND_CHARACTERS,
        read_place_track_routing() or PlaceTrackRouting.SEND_AND_VOLUME,
    )


def ask_places_choices(parent: QWidget, layout: PlacesLayout | None = None) -> bool:
    """Ask the places' layout, then its routing, when never chosen, and remember them; False when the user cancels.
    `layout` given (Ongoing ▸ Add places decides it): only its routing is asked."""
    if layout is None:
        layout = read_places_layout()
    if layout is None:
        layout = _ask_choice(
            parent,
            QCoreApplication.translate("MontagePlacesChoices", "How should the places be laid out?"),
            tuple(PlacesLayout),
        )
        if layout is None:
            return False
        save_places_layout(layout)
    if layout.is_one_track and read_one_track_routing() is None:
        routing = _ask_choice(
            parent,
            QCoreApplication.translate("MontagePlacesChoices", "How do the voices reach the places?"),
            tuple(OneTrackRouting),
        )
        if routing is None:
            return False
        save_one_track_routing(routing)
    if not layout.is_one_track and read_place_track_routing() is None:
        routing = _ask_choice(
            parent,
            QCoreApplication.translate("MontagePlacesChoices", "How do the voices reach each place?"),
            tuple(PlaceTrackRouting),
        )
        if routing is None:
            return False
        save_place_track_routing(routing)
    return True


def _ask_choice(parent: QWidget, question: str, choices: tuple[Enum, ...]) -> Enum | None:
    """One question, its choices in a list (the first one proposed); None when cancelled."""
    texts = [describe_places_choice(choice) for choice in choices]
    title = QCoreApplication.translate("MontagePlacesChoices", "Places in the Reaper project")
    later = QCoreApplication.translate("MontagePlacesChoices", "You can change it later in Settings.")
    answer, is_accepted = QInputDialog.getItem(parent, title, f"{question}\n{later}", texts, 0, False)
    return choices[texts.index(answer)] if is_accepted and answer in texts else None
