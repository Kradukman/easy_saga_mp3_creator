"""Actors page of the project: the actors on the left, the selected actor's card on the right.

The card holds the name, the ways to reach the actor (Discord, mail, forum PM…), notes, and
the characters they play (tick a character to cast this actor). Every change is sent to the
project at once (and saved with it); the page is refreshed from the project.
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QInputDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.remembered_splitter import remember_splitter_sizes
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField, filter_list_items
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice, ColumnChoices
from easy_saga.core.project.project_actors import SUGGESTED_CONTACT_KINDS
from easy_saga.core.project.project_model import Actor, ActorContact, ProjectCharacter

_ACTOR_ID_ROLE = Qt.ItemDataRole.UserRole + 1
_KIND_COLUMN, _VALUE_COLUMN = range(2)
# Notes are sent once the user pauses typing.
_NOTES_SAVE_DELAY_MILLISECONDS = 600
_DEFAULT_SPLITTER_SIZES = [300, 700]


class ActorsPage(DockableArea):
    """List of actors + the selected actor's card."""

    actor_add_requested = Signal()
    actor_changed = Signal(object)  # Actor
    actor_removal_requested = Signal(str)  # actor id
    character_cast = Signal(str, str)  # character id, actor id ("" uncasts)

    def __init__(self) -> None:
        super().__init__("actors", has_title_bar=False)
        self._actors: tuple[Actor, ...] = ()
        self._characters: tuple[ProjectCharacter, ...] = ()
        self._selected_actor_id = ""
        self._is_refreshing = False
        self._notes_timer = QTimer(self, singleShot=True, interval=_NOTES_SAVE_DELAY_MILLISECONDS)
        self._notes_timer.timeout.connect(self._send_actor_card)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.list_area = DockableArea("actors.list", content=self._build_actor_list())
        self.card_area = DockableArea("actors.card", content=self._build_actor_card())
        splitter.addWidget(self.list_area.home)
        splitter.addWidget(self.card_area.home)
        remember_splitter_sizes(splitter, "actors/splitter_state", _DEFAULT_SPLITTER_SIZES)
        page_layout = QVBoxLayout(self.area_body)
        spacing.apply_page_margins(page_layout)
        page_layout.addWidget(splitter)
        self.retranslate()
        self._show_selected_actor()
        follow_changes(self, on_language_change=self.retranslate)

    # ----- Public API -------------------------------------------------------

    def set_people(self, actors: tuple[Actor, ...], characters: tuple[ProjectCharacter, ...]) -> None:
        """Show the project's actors and characters (the selected actor stays selected)."""
        if (actors, characters) == (self._actors, self._characters):
            return
        self._actors = actors
        self._characters = characters
        self._refresh_actor_list()
        self._show_selected_actor()

    def select_actor(self, actor_id: str) -> None:
        """Select an actor (e.g. one just added) and put the cursor in their name."""
        self._selected_actor_id = actor_id
        self._refresh_actor_list()
        self._show_selected_actor()
        self.name_field.setFocus()
        self.name_field.selectAll()

    def retranslate(self) -> None:
        self.search_field.setPlaceholderText(self.tr("Search an actor…"))
        self.actor_list.setAccessibleName(self.tr("Actors"))
        self.add_actor_button.setText(self.tr("+ Actor"))
        self.remove_actor_button.setText(self.tr("Remove"))
        self.name_label.setText(self.tr("Name:"))
        self.contacts_label.setText(self.tr("Contacts:"))
        self.add_contact_button.setText(self.tr("+ Contact"))
        self.remove_contact_button.setText(self.tr("Remove contact"))
        self.notes_label.setText(self.tr("Notes:"))
        self.characters_label.setText(self.tr("Characters played:"))
        self.contacts_table.setHorizontalHeaderLabels([self.tr("Kind"), self.tr("Contact")])
        self.empty_card_label.setText(self.tr("Add an actor with “+ Actor”, then tick the characters they play."))

    # ----- Building ---------------------------------------------------------

    def _build_actor_list(self) -> QWidget:
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._filter_actor_list)
        self.actor_list = QListWidget()
        self.actor_list.currentItemChanged.connect(self._on_actor_selected)
        self.add_actor_button = QPushButton()
        self.add_actor_button.clicked.connect(self.actor_add_requested)
        self.remove_actor_button = QPushButton()
        self.remove_actor_button.clicked.connect(self._on_remove_actor_clicked)
        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.add_actor_button)
        buttons_layout.addWidget(self.remove_actor_button)
        list_column = QWidget()
        list_layout = QVBoxLayout(list_column)
        list_layout.setContentsMargins(0, 0, spacing.SPACING_M, 0)
        list_layout.setSpacing(spacing.SPACING_S)
        style_state.set_style_role(self.add_actor_button, "primary")
        list_layout.addWidget(self.search_field)
        list_layout.addWidget(self.actor_list, stretch=1)
        list_layout.addLayout(buttons_layout)
        return list_column

    def _build_actor_card(self) -> QWidget:
        self.name_label, self.contacts_label, self.notes_label, self.characters_label = (
            QLabel(),
            QLabel(),
            QLabel(),
            QLabel(),
        )
        self.name_field = QLineEdit()
        self.name_field.editingFinished.connect(self._send_actor_card)
        self.contacts_table = self._build_contacts_table()
        self.add_contact_button = QPushButton()
        self.add_contact_button.clicked.connect(self._add_contact_row)
        self.remove_contact_button = QPushButton()
        self.remove_contact_button.clicked.connect(self._remove_contact_row)
        contact_buttons_layout = QHBoxLayout()
        contact_buttons_layout.addWidget(self.add_contact_button)
        contact_buttons_layout.addWidget(self.remove_contact_button)
        contact_buttons_layout.addStretch()
        self.notes_field = QPlainTextEdit()
        self.notes_field.textChanged.connect(self._on_notes_edited)
        self.characters_list = QListWidget()
        self.characters_list.itemChanged.connect(self._on_character_ticked)
        self.empty_card_label = QLabel()
        self.empty_card_label.setWordWrap(True)
        self.actor_card = QWidget()
        style_state.set_text_role(self.empty_card_label, "muted")
        card_layout = QFormLayout(self.actor_card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        spacing.apply_form_spacing(card_layout)
        card_layout.addRow(self.name_label, self.name_field)
        card_layout.addRow(self.contacts_label, self.contacts_table)
        card_layout.addRow("", contact_buttons_layout)
        card_layout.addRow(self.notes_label, self.notes_field)
        card_layout.addRow(self.characters_label, self.characters_list)
        link_form_labels(card_layout)
        card_column = QWidget()
        card_column_layout = QVBoxLayout(card_column)
        card_column_layout.setContentsMargins(spacing.SPACING_M, 0, 0, 0)
        card_column_layout.addWidget(self.empty_card_label)
        card_column_layout.addWidget(self.actor_card)
        return card_column

    # ----- Showing ----------------------------------------------------------

    def _refresh_actor_list(self) -> None:
        self._is_refreshing = True
        self.actor_list.clear()
        for actor in sorted(self._actors, key=lambda shown_actor: shown_actor.name.casefold()):
            actor_item = QListWidgetItem(actor.name or self.tr("(no name)"))
            actor_item.setData(_ACTOR_ID_ROLE, actor.actor_id)
            self.actor_list.addItem(actor_item)
            if actor.actor_id == self._selected_actor_id:
                self.actor_list.setCurrentItem(actor_item)
        self._is_refreshing = False
        self._filter_actor_list(self.search_field.text())

    def _show_selected_actor(self) -> None:
        """Fill the card with the selected actor (hidden when none)."""
        actor = self._find_selected_actor()
        self.actor_card.setVisible(actor is not None)
        self.empty_card_label.setVisible(actor is None)
        self.remove_actor_button.setEnabled(actor is not None)
        if actor is None:
            return
        self._is_refreshing = True
        if not self.name_field.hasFocus():
            self.name_field.setText(actor.name)
        self._fill_contacts_table(actor.contacts)
        if not self.notes_field.hasFocus():
            self.notes_field.setPlainText(actor.notes)
        self._fill_characters_list(actor.actor_id)
        self._is_refreshing = False

    def _fill_contacts_table(self, contacts: tuple[ActorContact, ...]) -> None:
        self.contacts_table.setRowCount(0)
        for contact in contacts:
            self._append_contact_row(contact)

    def _append_contact_row(self, contact: ActorContact) -> None:
        row = self.contacts_table.rowCount()
        self.contacts_table.insertRow(row)
        kind_item = QTableWidgetItem(contact.kind)
        kind_item.setFlags(kind_item.flags() & ~Qt.ItemFlag.ItemIsEditable)  # picked from its list
        kind_item.setToolTip(self.tr("Click to choose the kind of contact"))
        self.contacts_table.setItem(row, _KIND_COLUMN, kind_item)
        self.contacts_table.setItem(row, _VALUE_COLUMN, QTableWidgetItem(contact.value))

    def _build_contacts_table(self) -> QTableWidget:
        """Like every table: the kind is picked from a list (a click on the cell, or Kind ▸ in the right-click menu),
        the contact itself is typed in place."""
        contacts_table = QTableWidget(0, 2)
        contacts_table.verticalHeader().hide()
        attach_table_behavior(
            contacts_table,
            lambda index: index.row() if index.isValid() else None,
            choice_columns={_KIND_COLUMN: self._build_contact_kind_choices()},
        )
        contacts_table.setSortingEnabled(False)  # the order the user gave
        contacts_table.itemChanged.connect(self._on_contacts_edited)
        return contacts_table

    def _build_contact_kind_choices(self) -> ColumnChoices:
        return ColumnChoices(
            title=lambda: self.tr("Kind"),
            list_choices=self._list_contact_kind_choices,
            choose=self._set_contact_kind,
        )

    def _list_contact_kind_choices(self, row: int) -> list[Choice]:
        """The usual kinds (and this row's own one), then Other… to type another."""
        current_kind = self.contacts_table.item(row, _KIND_COLUMN).text()
        kinds = list(dict.fromkeys([*SUGGESTED_CONTACT_KINDS, *([current_kind] if current_kind else [])]))
        kind_choices = [Choice(kind, kind, is_current=kind == current_kind) for kind in kinds]
        return [*kind_choices, SEPARATOR, Choice(self.tr("Other…"), None)]

    def _set_contact_kind(self, row: int, kind: str | None) -> None:
        if kind is None:  # Other…: typed
            kind, is_accepted = QInputDialog.getText(self, self.tr("Kind of contact"), self.tr("Kind of contact:"))
            if not is_accepted or not kind.strip():
                return
        self.contacts_table.item(row, _KIND_COLUMN).setText(kind.strip())  # itemChanged: the card is sent

    def _fill_characters_list(self, actor_id: str) -> None:
        """Every character, ticked when this actor plays them; another actor's name is shown."""
        actor_names_by_id = {actor.actor_id: actor.name for actor in self._actors}
        self.characters_list.clear()
        for character in sorted(self._characters, key=lambda shown_character: shown_character.name.casefold()):
            item_text = character.name
            if character.actor_id and character.actor_id != actor_id:
                item_text = self.tr("{0} (played by {1})").format(
                    character.name, actor_names_by_id.get(character.actor_id, "?")
                )
            character_item = QListWidgetItem(item_text)
            character_item.setData(_ACTOR_ID_ROLE, character.character_id)
            character_item.setFlags(character_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            is_played = character.actor_id == actor_id
            character_item.setCheckState(Qt.CheckState.Checked if is_played else Qt.CheckState.Unchecked)
            self.characters_list.addItem(character_item)

    def _filter_actor_list(self, search_text: str) -> None:
        filter_list_items(self.actor_list, search_text)

    def _find_selected_actor(self) -> Actor | None:
        return next((actor for actor in self._actors if actor.actor_id == self._selected_actor_id), None)

    # ----- Editing ----------------------------------------------------------

    def _on_actor_selected(self, current_item: QListWidgetItem | None, _previous_item: QListWidgetItem | None) -> None:
        if self._is_refreshing or current_item is None:
            return
        self._send_actor_card()  # pending notes of the previous actor
        self._selected_actor_id = current_item.data(_ACTOR_ID_ROLE)
        self._show_selected_actor()

    def _on_remove_actor_clicked(self) -> None:
        if self._selected_actor_id:
            self.actor_removal_requested.emit(self._selected_actor_id)

    def _add_contact_row(self) -> None:
        self._append_contact_row(ActorContact(SUGGESTED_CONTACT_KINDS[0], ""))
        self.contacts_table.editItem(self.contacts_table.item(self.contacts_table.rowCount() - 1, _VALUE_COLUMN))

    def _remove_contact_row(self) -> None:
        current_row = self.contacts_table.currentRow()
        if current_row >= 0:
            self.contacts_table.removeRow(current_row)
            self._send_actor_card()

    def _on_contacts_edited(self, *_changed: object) -> None:
        if not self._is_refreshing:
            self._send_actor_card()

    def _on_notes_edited(self) -> None:
        if not self._is_refreshing:
            self._notes_timer.start()

    def _on_character_ticked(self, character_item: QListWidgetItem) -> None:
        if self._is_refreshing or not self._selected_actor_id:
            return
        character_id = character_item.data(_ACTOR_ID_ROLE)
        is_played = character_item.checkState() == Qt.CheckState.Checked
        self.character_cast.emit(character_id, self._selected_actor_id if is_played else "")

    def _send_actor_card(self) -> None:
        """The card as it is now, sent to the project if something changed."""
        self._notes_timer.stop()
        actor = self._find_selected_actor()
        if actor is None or self._is_refreshing:
            return
        edited_actor = Actor(
            actor_id=actor.actor_id,
            name=self.name_field.text().strip() or actor.name,
            contacts=self._read_contacts(),
            notes=self.notes_field.toPlainText(),
        )
        if edited_actor != actor:
            self.actor_changed.emit(edited_actor)

    def _read_contacts(self) -> tuple[ActorContact, ...]:
        contacts = []
        for row in range(self.contacts_table.rowCount()):
            kind_item = self.contacts_table.item(row, _KIND_COLUMN)
            value_item = self.contacts_table.item(row, _VALUE_COLUMN)
            kind = kind_item.text().strip() if kind_item is not None else ""
            value = value_item.text().strip() if value_item is not None else ""
            if kind or value:
                contacts.append(ActorContact(kind, value))
        return tuple(contacts)
