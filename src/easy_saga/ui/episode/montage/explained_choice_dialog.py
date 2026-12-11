"""A question with a few answers, each explained under it: one radio button per answer, then OK / Cancel.

Used by Edit and Mix ▸ Ongoing ▸ Add places (what the places do where the user already automated some): a message box
holds only one-line buttons, too short to say what each answer does.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from PySide6.QtWidgets import QButtonGroup, QDialog, QDialogButtonBox, QRadioButton, QVBoxLayout, QWidget

from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme.spacing import apply_dialog_margins

ChoiceValue = TypeVar("ChoiceValue")


@dataclass(frozen=True)
class ExplainedChoice(Generic[ChoiceValue]):
    """An answer: what it gives back, its label, what it does."""

    value: ChoiceValue
    label: str
    explanation: str


def ask_explained_choice(
    parent: QWidget, title: str, question: str, choices: Sequence[ExplainedChoice[ChoiceValue]]
) -> ChoiceValue | None:
    """The value of the answer the user chose (the first one is checked at first); None: cancelled."""
    choice_dialog = ExplainedChoiceDialog(parent, title, question, choices)
    if not choice_dialog.exec():
        return None
    return choice_dialog.get_chosen_value()


class ExplainedChoiceDialog(QDialog):
    """The question, then each answer: its radio button, its explanation in muted text under it."""

    def __init__(
        self, parent: QWidget, title: str, question: str, choices: Sequence[ExplainedChoice[ChoiceValue]]
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self._choices = tuple(choices)
        question_label = build_hint_label()
        question_label.setText(question)
        self.choice_buttons = [QRadioButton(choice.label) for choice in self._choices]
        self._button_group = QButtonGroup(self)
        for button in self.choice_buttons:
            self._button_group.addButton(button)
        self.choice_buttons[0].setChecked(True)
        dialog_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dialog_buttons.accepted.connect(self.accept)
        dialog_buttons.rejected.connect(self.reject)
        style_state.set_primary_buttons(dialog_buttons)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(question_label)
        for choice, button in zip(self._choices, self.choice_buttons, strict=True):
            explanation_label = build_hint_label()
            explanation_label.setText(choice.explanation)
            dialog_layout.addWidget(button)
            dialog_layout.addWidget(explanation_label)
        dialog_layout.addWidget(dialog_buttons)

    def get_chosen_value(self) -> ChoiceValue:
        """The value of the choice the user ticked."""
        checked_index = next(index for index, button in enumerate(self.choice_buttons) if button.isChecked())
        return self._choices[checked_index].value
